export default function Disclaimer({ text }: { text: string }) {
  return (
    <footer className="mt-8 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-900" data-testid="disclaimer">
      <strong>Honest boundary.</strong> {text}
    </footer>
  );
}
