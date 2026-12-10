import type { AdmetBackendsInfo, AdmetResult, Health, Molecule } from "./types";

async function jsonOrThrow(res: Response) {
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  health: (): Promise<Health> => fetch("/api/health").then(jsonOrThrow),

  seeds: (): Promise<{ names: string[]; note: string }> =>
    fetch("/api/seeds").then(jsonOrThrow),

  importMolecule: (kind: string, value: string, name?: string): Promise<Molecule> =>
    fetch("/api/molecules", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind, value, name }),
    }).then(jsonOrThrow),

  listMolecules: (): Promise<Molecule[]> => fetch("/api/molecules").then(jsonOrThrow),

  svgUrl: (id: number) => `/api/molecules/${id}/svg`,

  admetBackends: (): Promise<AdmetBackendsInfo> =>
    fetch("/api/admet/backends").then(jsonOrThrow),

  computeAdmet: (id: number, backend = "baseline"): Promise<AdmetResult> =>
    fetch(`/api/molecules/${id}/admet?backend=${backend}`, { method: "POST" }).then(jsonOrThrow),

  mol3d: (id: number): Promise<string> =>
    fetch(`/api/molecules/${id}/mol3d`).then((r) => {
      if (!r.ok) throw new Error(`3D fetch failed: ${r.status}`);
      return r.text();
    }),
};
