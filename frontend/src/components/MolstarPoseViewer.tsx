import { useEffect, useRef, useState } from "react";
import { createPluginUI } from "molstar/lib/mol-plugin-ui";
import { renderReact18 } from "molstar/lib/mol-plugin-ui/react18";
import { DefaultPluginUISpec } from "molstar/lib/mol-plugin-ui/spec";
import type { PluginUIContext } from "molstar/lib/mol-plugin-ui/context";
import "molstar/lib/mol-plugin-ui/skin/light.scss";

interface Props {
  /** Receptor structure URL (cached mmCIF/PDB, from our own API). */
  structureUrl: string;
  structureFormat?: "mmcif" | "pdb";
  /** Pose SDF URL (a single docked pose, from our own API). */
  poseUrl: string | null;
}

/**
 * Mol* viewer overlaying a docked pose (SDF) on its receptor. Both files come
 * from the local API, so it works offline on cached data. Degrades to a message
 * if WebGL is unavailable, leaving the run/score tables usable.
 */
export default function MolstarPoseViewer({ structureUrl, structureFormat = "mmcif", poseUrl }: Props) {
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
      if (!plugin || !ready) return;
      try {
        await plugin.clear();
        // Receptor (cartoon via default preset).
        const recData = await plugin.builders.data.download(
          { url: structureUrl, isBinary: false, label: "receptor" },
          { state: { isGhost: true } }
        );
        const recTraj = await plugin.builders.structure.parseTrajectory(
          recData,
          structureFormat === "pdb" ? "pdb" : "mmcif"
        );
        await plugin.builders.structure.hierarchy.applyPreset(recTraj, "default");

        // Docked pose (ball-and-stick), overlaid in the same frame.
        if (poseUrl) {
          const poseData = await plugin.builders.data.download(
            { url: poseUrl, isBinary: false, label: "pose" },
            { state: { isGhost: true } }
          );
          const poseTraj = await plugin.builders.structure.parseTrajectory(poseData, "sdf");
          const model = await plugin.builders.structure.createModel(poseTraj);
          const struct = await plugin.builders.structure.createStructure(model);
          await plugin.builders.structure.representation.addRepresentation(struct, {
            type: "ball-and-stick",
          });
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to render the pose.");
      }
    }
    void load();
  }, [structureUrl, structureFormat, poseUrl, ready]);

  return (
    <div className="molstar-host h-80 w-full md:h-96" data-testid="molstar-pose-host">
      <div ref={hostRef} className="absolute inset-0" />
      {error && (
        <div className="absolute inset-0 flex items-center justify-center p-4 text-center text-sm text-slate-200">
          Pose view unavailable here: {error}
          <br />
          (The run and score tables below are unaffected.)
        </div>
      )}
    </div>
  );
}
