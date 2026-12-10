import { QueryClient, QueryClientProvider, type FetchQueryOptions } from "@tanstack/react-query";
import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router-dom";

/** Prefetch the page's queries (through the stubbed fetch), then render it to HTML at `path`. */
export async function renderPage(
  page: ReactElement,
  opts: { path: string; route?: string; queries: FetchQueryOptions<any, any, any, any>[] },
): Promise<string> {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  for (const q of opts.queries) await client.prefetchQuery(q);
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[opts.path]}>
        <Routes>
          <Route path={opts.route ?? opts.path} element={page} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
