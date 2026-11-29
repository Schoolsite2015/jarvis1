import { VaultPanel } from "./VaultPanel";
import type { FormRequest } from "./LiveFormAssistant";
import { Button } from "./ui";

export function FormCommandTask({ command, halted, onClose }: { command: FormRequest; halted: boolean; onClose: () => void }) {
  return <aside aria-label="Application form task" className="flex flex-col w-[min(48vw,720px)] min-w-[340px] h-full overflow-hidden rounded-xl border border-warning/30 bg-surface-1">
    <div className="flex items-center justify-between p-3 gap-3 border-b border-line">
      <h2 className="text-base font-semibold text-text">Let's fill your application</h2>
      <Button variant="ghost" size="sm" onClick={onClose}>Close form task</Button>
    </div>
    <div className="flex-1 min-h-0"><VaultPanel workflow command={command} halted={halted} /></div>
  </aside>;
}
