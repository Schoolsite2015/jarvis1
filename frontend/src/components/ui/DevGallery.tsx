import React, { useState } from "react";
import { Bell, Brain, Check, Sparkles, Terminal } from "lucide-react";
import { ACCENT_OPTIONS, useTheme } from "../../theme/theme";
import { formatKolkataAbsolute, formatKolkataRelative, formatRunCount, formatScheduleType } from "../../utils/format";
import {
  Banner,
  Button,
  Card,
  Checkbox,
  Chip,
  ConfirmDialog,
  ConsentCard,
  Drawer,
  EmptyState,
  ErrorBanner,
  Input,
  Keycap,
  ListRow,
  LoadingSkeleton,
  Modal,
  NumberInput,
  Select,
  StatusPill,
  Switch,
  Tabs,
  ToastItem,
  Tooltip,
} from "./index";

export const DevGallery: React.FC = () => {
  const { themePref, setThemePref, accent, setAccent } = useTheme();
  const [selectVal, setSelectVal] = useState("volt");
  const [numVal, setNumVal] = useState("120");
  const [checked, setChecked] = useState(false);
  const [switched, setSwitched] = useState(true);
  const [segTab, setSegTab] = useState("a");
  const [underTab, setUnderTab] = useState("t1");
  const [modalOpen, setModalOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  return (
    <div className="min-h-screen overflow-y-auto bg-bg text-text p-8 space-y-6">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line pb-5">
          <div>
            <p className="font-dot text-2xl font-bold text-text">JARVIS UI PRIMITIVES GALLERY</p>
            <p className="text-sm text-text-2 mt-1">
              Dev-only showcase · Hindi fallback check: सब शांत है · आज के कार्य
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {(["night", "day", "system"] as const).map((t) => (
              <Button key={t} variant={themePref === t ? "primary" : "secondary"} size="sm" onClick={() => setThemePref(t)}>
                Theme: {t}
              </Button>
            ))}
            {ACCENT_OPTIONS.map((opt) => (
              <Button key={opt.id} variant={accent === opt.id ? "primary" : "ghost"} size="sm" onClick={() => setAccent(opt.id)}>
                {opt.label}
              </Button>
            ))}
          </div>
        </div>

        <Card title="Buttons & status pills" subtitle="32 / 36 / 44px pills, active scale 0.98">
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="primary" size="lg">Primary lg</Button>
            <Button variant="primary" size="md">Primary md</Button>
            <Button variant="secondary" size="md">Secondary md</Button>
            <Button variant="ghost" size="sm">Ghost sm</Button>
            <Button variant="danger" size="md">Danger outline</Button>
            <Button variant="primary" size="md" disabled disabledReason="Select consent first">Disabled with reason</Button>
            <Tooltip content="Tooltip with 400ms delay">
              <Button variant="secondary" size="md" iconOnly aria-label="Show info"><Sparkles size={16} /></Button>
            </Tooltip>
          </div>
          <div className="flex flex-wrap items-center gap-2.5 mt-4">
            <StatusPill status="online" label="Core connected" />
            <StatusPill status="working" label="Thinking" />
            <StatusPill status="warning" label="Experimental" />
            <StatusPill status="offline" label="Offline" />
            <StatusPill status="error" label="Unavailable" />
            <Chip>General</Chip>
            <Chip tone="sticker">Experimental</Chip>
            <Keycap>Ctrl</Keycap> + <Keycap>Shift</Keycap> + <Keycap>K</Keycap>
          </div>
        </Card>

        <Card title="Inputs & custom accessible select" subtitle="No native select popups anywhere">
          <div className="grid md:grid-cols-3 gap-4">
            <Input label="Reminder name" placeholder="Morning standup" helperText="Saved locally in SQLite" />
            <Select
              label="Availability status"
              value={selectVal}
              onChange={setSelectVal}
              options={[
                { value: "volt", label: "Available" },
                { value: "busy", label: "Busy" },
                { value: "meeting", label: "In a meeting" },
              ]}
            />
            <NumberInput
              label="Duration (minutes)"
              value={numVal}
              onChange={setNumVal}
              presets={[{ label: "30m", value: "30" }, { label: "1h", value: "60" }, { label: "2h", value: "120" }]}
            />
          </div>
          <div className="grid md:grid-cols-2 gap-4 mt-4">
            <div className="space-y-3">
              <Checkbox checked={checked} onChange={setChecked} label="Custom 20px checkbox" />
              <div className="flex items-center gap-3">
                <Switch checked={switched} onChange={setSwitched} ariaLabel="Toggle setting" />
                <span className="text-sm text-text-2">Switch state: {switched ? "On" : "Off"}</span>
              </div>
            </div>
            <ConsentCard
              checked={checked}
              onChange={setChecked}
              label="I consent to speech recognition and local test processing."
              helperText="Entire row is clickable."
            />
          </div>
        </Card>

        <Card title="Tabs, list rows, banners & overlays">
          <div className="space-y-4">
            <Tabs
              activeId={segTab}
              onChange={setSegTab}
              items={[
                { id: "a", label: "Reminders" },
                { id: "b", label: "Student Life" },
                { id: "c", label: "Briefings" },
              ]}
            />
            <Tabs
              activeId={underTab}
              onChange={setUnderTab}
              items={[
                { id: "t1", label: "Memory Center", icon: <Brain size={14} /> },
                { id: "t2", label: "Private Vault" },
                { id: "t3", label: "Form Review" },
                { id: "t4", label: "Memories" },
                { id: "t5", label: "Knowledge Base" },
                { id: "t6", label: "Snapshots" },
              ]}
            />
            <ListRow actions={<Button size="sm" variant="ghost">Run</Button>}>
              <div>
                <p className="text-sm font-medium text-text">Morning physics revision</p>
                <p className="text-xs text-text-3">
                  {formatScheduleType("once")} · {formatKolkataAbsolute("2026-10-26T01:26:39.289004+00:00")} · {formatRunCount(1)} · Relative: {formatKolkataRelative(new Date().toISOString())}
                </p>
              </div>
            </ListRow>
            <Banner tone="warning" title="Experimental speech capture">
              Local Hindi and Hinglish recognition can misrecognize names. Review before confirming.
            </Banner>
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => setModalOpen(true)}>Open Modal</Button>
              <Button onClick={() => setDrawerOpen(true)}>Open Drawer</Button>
              <Button variant="danger" onClick={() => setConfirmOpen(true)}>Open Confirm Dialog</Button>
            </div>
          </div>
        </Card>

        <div className="grid md:grid-cols-3 gap-4">
          <EmptyState icon={<Bell size={20} />} title="Sab shaant hai" help="Koi task pending nahi right now." />
          <LoadingSkeleton rows={2} />
          <ErrorBanner message="Local connection unavailable" details="ECONNREFUSED 127.0.0.1:8000" onRetry={() => {}} />
        </div>

        <ToastItem
          item={{ id: "demo", level: "success", title: "Ready", message: "All tokens active across Night and Day.", actionLabel: "Inspect", onAction: () => {} }}
          onDismiss={() => {}}
        />

        <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Sample modal">
          <p className="text-sm text-text-2">Focus trapped inside cleanly with plain scrim.</p>
        </Modal>
        <Drawer open={drawerOpen} onClose={() => setDrawerOpen(false)} title="Detail drawer">
          <div className="flex items-center gap-2 text-sm text-text-2">
            <Terminal size={16} /> <span className="font-mono">Execution id: exec-0192</span>
          </div>
        </Drawer>
        <ConfirmDialog
          open={confirmOpen}
          onCancel={() => setConfirmOpen(false)}
          onConfirm={() => setConfirmOpen(false)}
          title="Delete scheduled reminder?"
          description="This permanently removes the scheduled reminder from SQLite."
          targetName="Morning physics revision"
          confirmLabel="Delete reminder"
        />
      </div>
    </div>
  );
};
export { Check };
