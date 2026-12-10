import { api } from "../api";

export default function Structure2D({ moleculeId, name }: { moleculeId: number; name: string }) {
  return (
    <div className="flex items-center justify-center rounded-lg bg-white p-2 ring-1 ring-slate-200">
      <img
        src={api.svgUrl(moleculeId)}
        alt={`2D structure of ${name}`}
        className="h-56 w-full object-contain md:h-72"
        data-testid="structure-2d"
      />
    </div>
  );
}
