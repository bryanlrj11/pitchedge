import { NavLink, Route, Routes } from "react-router-dom";

import Match from "@/pages/Match";
import Matches from "@/pages/Matches";
import Models from "@/pages/Models";
import Pipeline from "@/pages/Pipeline";

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-3 py-1 text-sm ${isActive ? "bg-muted font-medium" : "text-muted-foreground hover:text-foreground"}`;

export default function App() {
  return (
    <div className="mx-auto flex min-h-screen max-w-7xl flex-col gap-4 p-4">
      <header className="flex flex-wrap items-center gap-4">
        <span className="font-semibold">pitchedge showcase</span>
        <nav className="flex gap-1">
          <NavLink to="/" end className={link}>
            Matches
          </NavLink>
          <NavLink to="/models" className={link}>
            Models
          </NavLink>
          <NavLink to="/pipeline" className={link}>
            Pipeline
          </NavLink>
        </nav>
        <span className="ml-auto text-xs text-muted-foreground">Made-up teams and data. Not betting advice.</span>
      </header>
      <main className="flex-1">
        <Routes>
          <Route path="/" element={<Matches />} />
          <Route path="/match/:id" element={<Match />} />
          <Route path="/models" element={<Models />} />
          <Route path="/pipeline" element={<Pipeline />} />
          <Route path="*" element={<p className="text-sm">Page not found.</p>} />
        </Routes>
      </main>
    </div>
  );
}
