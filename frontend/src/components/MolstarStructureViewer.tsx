import { useEffect, useRef, useState } from "react";
import { createPluginUI } from "molstar/lib/mol-plugin-ui";
import { renderReact18 } from "molstar/lib/mol-plugin-ui/react18";
import { DefaultPluginUISpec } from "molstar/lib/mol-plugin-ui/spec";
import type { PluginUIContext } from "molstar/lib/mol-plugin-ui/context";
import "molstar/lib/mol-plugin-ui/skin/light.scss";

interface Props {
  /** URL serving the cached mmCIF/PDB file (from our own API, offline-capable). */
  url: string | null;
  format?: "mmcif" | "pdb";
  label?: string;
}

/**
 * Mol* protein-structure viewer. Loads a macromolecular structure from a local
 * API URL (the cached PDB/AlphaFold file), so it works offline once imported.
 * Degrades to a message if WebGL is unavailable, leaving the rest of the target
 * panel (provenance, ligands, pocket) usable.
 */
export default function MolstarStructureViewer({ url, format = "mmcif", label }: Props) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const pluginRef = useRef<PluginUIContext | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let disposed = false;
    async function init() {
      if (!hostRef.current) return;
      try {
        const plugin = await createPluginUI({
          target: hostRef.current,
          render: renderReact18,
          spec: {
            ...DefaultPluginUISpec(),
            layout: { initial: { isExpanded: false, showControls: false, controlsDisplay: "reactive" } },
          },
        });
        if (disposed) {
          plugin.dispose();
          return;
        }
        pluginRef.current = plugin;
        setReady(true);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Mol* failed to initialize (WebGL unavailable?).");
      }
    }
    void init();
    return () => {
      disposed = true;
      pluginRef.current?.dispose();
      pluginRef.current = null;
    };
  }, []);

  useEffect(() => {
    async function load() {
      const plugin = pluginRef.current;
      if (!plugin || !ready || !url) return;
      try {
        await plugin.clear();
        const data = await plugin.builders.data.download(
          { url, isBinary: false, label: label ?? "structure" },
          { state: { isGhost: true } }
        );
        const fmt = format === "pdb" ? "pdb" : "mmcif";
        const traj = await plugin.builders.structure.parseTrajectory(data, fmt);
        await plugin.builders.structure.hierarchy.applyPreset(traj, "default");
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to render structure.");
      }
    }
    void load();
  }, [url, format, label, ready]);

  return (
    <div className="molstar-host h-80 w-full md:h-96" data-testid="molstar-structure-host">
      <div ref={hostRef} className="absolute inset-0" />
      {error && (
        <div className="absolute inset-0 flex items-center justify-center p-4 text-center text-sm text-slate-200">
          Structure view unavailable here: {error}
          <br />
          (Provenance, ligands and the pocket box below are unaffected.)
        </div>
      )}
      {!url && !error && (
        <div className="absolute inset-0 flex items-center justify-center text-sm text-slate-400">
          Import a target to see its 3D structure.
        </div>
      )}
    </div>
  );
}
