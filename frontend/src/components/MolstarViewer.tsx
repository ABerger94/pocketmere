import { useEffect, useRef, useState } from "react";
import { createPluginUI } from "molstar/lib/mol-plugin-ui";
import { renderReact18 } from "molstar/lib/mol-plugin-ui/react18";
import { DefaultPluginUISpec } from "molstar/lib/mol-plugin-ui/spec";
import type { PluginUIContext } from "molstar/lib/mol-plugin-ui/context";
import "molstar/lib/mol-plugin-ui/skin/light.scss";

interface Props {
  molblock: string | null;
  label?: string;
}

/**
 * Mol* 3D viewer (design doc §5 — the PDB's own viewer). Initializes the plugin
 * once, then (re)loads a MOL block whenever `molblock` changes. If WebGL is
 * unavailable (e.g. a headless environment), it shows a message instead of
 * crashing the app, so 2D + descriptors remain usable.
 */
export default function MolstarViewer({ molblock, label }: Props) {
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
            layout: {
              initial: {
                isExpanded: false,
                showControls: false,
                controlsDisplay: "reactive",
              },
            },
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
      if (!plugin || !ready || !molblock) return;
      try {
        await plugin.clear();
        const data = await plugin.builders.data.rawData({ data: molblock, label: label ?? "molecule" });
        const traj = await plugin.builders.structure.parseTrajectory(data, "mol");
        await plugin.builders.structure.hierarchy.applyPreset(traj, "default");
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to render 3D structure.");
      }
    }
    void load();
  }, [molblock, label, ready]);

  return (
    <div className="molstar-host h-72 w-full md:h-80" data-testid="molstar-host">
      <div ref={hostRef} className="absolute inset-0" />
      {error && (
        <div className="absolute inset-0 flex items-center justify-center p-4 text-center text-sm text-slate-200">
          3D view unavailable here: {error}
          <br />
          (The 2D depiction and descriptors above are unaffected.)
        </div>
      )}
      {!molblock && !error && (
        <div className="absolute inset-0 flex items-center justify-center text-sm text-slate-400">
          Import a molecule to see its 3D conformer.
        </div>
      )}
    </div>
  );
}
