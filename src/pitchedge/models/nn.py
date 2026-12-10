"""Neural net: team embeddings (dim 8) plus a feature MLP (hidden, hidden/2) -> two softplus goal rates.

Poisson negative log-likelihood, Adam (lr, weight decay), early stopping on the last training season, CPU,
fixed seed. Defaults: hidden 32, lr 3e-3, no weight decay; `pitchedge.tuning` searches all three.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import torch
from torch import nn

from pitchedge.db.tables import FEATURE_COLUMNS
from pitchedge.models.grid import grids_from_rates

EMB_DIM = 8
MAX_EPOCHS = 300
PATIENCE = 15
BATCH = 256


class _Net(nn.Module):
    def __init__(self, n_teams: int, n_feat: int, hidden: int) -> None:
        super().__init__()
        self.emb = nn.Embedding(n_teams + 1, EMB_DIM)  # row 0 = unseen team
        self.mlp = nn.Sequential(
            nn.Linear(n_feat + 2 * EMB_DIM, hidden),
            nn.ReLU(),
            nn.Linear(hidden, hidden // 2),
            nn.ReLU(),
            nn.Linear(hidden // 2, 2),
            nn.Softplus(),
        )

    def forward(self, feats: torch.Tensor, home: torch.Tensor, away: torch.Tensor) -> torch.Tensor:
        out: torch.Tensor = self.mlp(torch.cat([feats, self.emb(home), self.emb(away)], dim=1)) + 1e-4
        return out


class NeuralNet:
    name = "neural_net"

    def __init__(self, seed: int = 7, lr: float = 3e-3, weight_decay: float = 0.0, hidden: int = 32) -> None:
        self.seed, self.lr, self.weight_decay, self.hidden = seed, lr, weight_decay, hidden

    def _tensors(self, d: pd.DataFrame) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        x = d[list(FEATURE_COLUMNS)].astype(float).fillna(self.mean)
        x = (x - self.mean) / self.std
        h = torch.tensor([self.team_idx.get(int(t), 0) for t in d.home_team_id])
        a = torch.tensor([self.team_idx.get(int(t), 0) for t in d.away_team_id])
        return torch.tensor(x.to_numpy(), dtype=torch.float32), h, a

    def fit(self, train: pd.DataFrame) -> None:
        torch.manual_seed(self.seed)
        torch.set_num_threads(1)
        x = train[list(FEATURE_COLUMNS)].astype(float)
        self.mean = x.mean().fillna(0.0)
        self.std = x.std().replace(0, 1).fillna(1.0)
        teams = sorted(set(train.home_team_id) | set(train.away_team_id))
        self.team_idx = {int(t): i + 1 for i, t in enumerate(teams)}
        last = train.season.max()
        fit_part = train[train.season < last] if train.season.nunique() > 1 else train
        val_part = train[train.season == last]
        self.net = _Net(len(teams), len(FEATURE_COLUMNS), self.hidden)
        opt = torch.optim.Adam(self.net.parameters(), lr=self.lr, weight_decay=self.weight_decay)
        loss_fn = nn.PoissonNLLLoss(log_input=False)
        xf, hf, af = self._tensors(fit_part)
        yf = torch.tensor(fit_part[["ft_home", "ft_away"]].to_numpy(float), dtype=torch.float32)
        xv, hv, av = self._tensors(val_part)
        yv = torch.tensor(val_part[["ft_home", "ft_away"]].to_numpy(float), dtype=torch.float32)
        gen = torch.Generator().manual_seed(self.seed)
        best, best_state, waited = float("inf"), None, 0
        for _ in range(MAX_EPOCHS):
            self.net.train()
            order = torch.randperm(len(xf), generator=gen)
            for start in range(0, len(xf), BATCH):
                idx = order[start : start + BATCH]
                opt.zero_grad()
                loss_fn(self.net(xf[idx], hf[idx], af[idx]), yf[idx]).backward()
                opt.step()
            self.net.eval()
            with torch.no_grad():
                val = float(loss_fn(self.net(xv, hv, av), yv))
            if val < best - 1e-5:
                best, waited = val, 0
                best_state = {k: v.clone() for k, v in self.net.state_dict().items()}
            else:
                waited += 1
                if waited >= PATIENCE:
                    break
        if best_state is not None:
            self.net.load_state_dict(best_state)

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        self.net.eval()
        with torch.no_grad():
            rates = self.net(*self._tensors(test)).numpy().astype(np.float64)
        return grids_from_rates(rates[:, 0], rates[:, 1])
