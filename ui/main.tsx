import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter/index.css";
import {
  ArrowLeft,
  ArrowUpRight,
  CalendarDays,
  Check,
  ChevronDown,
  ChevronsRight,
  Filter,
  Headphones,
  History,
  Inbox,
  LoaderCircle,
  LockKeyhole,
  MessageCircle,
  MessagesSquare,
  Package,
  RefreshCw,
  Search,
  Send,
  Settings2,
  ShieldCheck,
  Timer,
  X,
  Truck,
  Activity,
  HandHeart,
} from "lucide-react";
import "./style.css";
const root = document.getElementById("root")!;
const frag = location.hash.slice(1).split("/");
if (frag[0] === "c" && frag[2]) {
  sessionStorage.clear();
  sessionStorage.setItem("customer", frag[1]);
  sessionStorage.setItem("session", frag[2]);
  history.replaceState(null, "", location.pathname);
}
const customer = sessionStorage.getItem("customer");
let token = sessionStorage.getItem("session") || "";
let starting: Promise<any> | undefined;
async function api(
  path: string,
  body?: unknown,
  method = body ? "POST" : "GET",
) {
  const r = await fetch("/api/web/" + path, {
    method,
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    if (r.status === 401 && token) {
      sessionStorage.removeItem("session");
      token = "";
      throw Error(
        "Session expired. Open a fresh private link or reload the desk.",
      );
    }
    throw Error(
      r.status === 409
        ? "This case changed. Check its current status."
        : r.status === 401
          ? "Access denied. Check your desk credentials."
          : "Could not connect. Please try again.",
    );
  }
  return r.json();
}
interface Row {
  ref: string;
  awb: string;
  name: string;
  brand: string;
  reason: string;
  lang: string;
  owner: string;
  state: string;
  city: string;
  failed: string;
  attempt: number;
  payment: string;
  reply: string;
  contact: string;
  corrected: boolean;
  resolved: string;
}
interface EventItem {
  id: number;
  kind: string;
  text: string;
  at: string;
}
interface Detail extends Row {
  last: number;
  events: EventItem[];
  operations: {
    action: string;
    attempts: number;
    state: string;
    change: string;
    revision: number;
    confirmed: string;
    finished: string | null;
  }[];
}
type Policy = { tone: string; languages: string[]; actions: string[] };
type Queue = {
  role: string;
  version: string;
  rows: Row[];
  brands: Record<string, Policy>;
};
const reasons: Record<string, string> = {
  CUSTOMER_NOT_REACHABLE: "Unreachable",
  FUTURE_DELIVERY_REQUESTED: "New delivery slot",
  ADDRESS_ISSUE: "Address issue",
  CUSTOMER_REFUSED: "Refused delivery",
  COD_NOT_READY: "Cash not ready",
};
const langs: Record<string, string> = {
  en: "English",
  hi: "हिन्दी",
  ta: "தமிழ்",
  hinglish: "Hinglish",
};
const owners: Record<string, string> = {
  desk: "Needs attention",
  bot: "Automated",
  human: "With you",
};
const labels: Record<string, string> = {
  ...owners,
  open: "Awaiting reply",
  offered: "Confirming",
  review: "Needs review",
  done: "Verified",
  silent: "Opted out",
  closed: "Closed",
  new: "New",
  pending: "Applying",
  uncertain: "Unverified",
};
const nice = (s: string) =>
  s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const time = (s: string) =>
  new Date(s).toLocaleTimeString("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  });
const age = (s: string) => {
  const m = Math.max(0, Math.floor((Date.now() - Date.parse(s)) / 60000));
  return m < 60
    ? m + "m"
    : m < 1440
      ? Math.floor(m / 60) + "h"
      : Math.floor(m / 1440) + "d";
};
const status = (r: Row) =>
  ["done", "silent", "closed", "uncertain", "pending"].includes(r.state)
    ? r.state
    : r.owner !== "bot"
      ? r.owner
      : r.state;
function Mark() {
  return (
    <span className="mark">
      <ChevronsRight size={28} strokeWidth={3} />
    </span>
  );
}
function Face({ row: r }: { row: Row }) {
  return (
    <span className={"face c" + (r.awb.charCodeAt(r.awb.length - 1) % 5)}>
      {r.name
        .split(" ")
        .map((x) => x[0])
        .slice(0, 2)
        .join("")}
    </span>
  );
}
function Badge({ row }: { row: Row }) {
  let s = status(row);
  return <span className={"badge " + s}>{labels[s]}</span>;
}
const chatKinds = ["agent", "operator", "customer"];
const choices: Record<string, string> = {
  checking: "I’m checking your delivery details now.",
  slot: "Which day and time slot would work for you?",
  thanks: "Thank you. I’ve noted your request.",
  hi: "मैं आपकी डिलीवरी की जानकारी देख रहा हूँ।",
  ta: "உங்கள் விநியோக விவரங்களைச் சரிபார்க்கிறேன்.",
  hinglish: "Main aapki delivery details check kar raha hoon.",
};
function Thread({ row: r, client = false }: { row: Detail; client?: boolean }) {
  const pane = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let el = pane.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [r.ref, r.last]);
  return (
    <div ref={pane} className="thread" role="log" aria-label="Conversation">
      {r.events
        .filter((e) => chatKinds.includes(e.kind))
        .map((e, i, list) => {
          const mine = (e.kind === "customer") === client;
          const date = (s: string) =>
            new Date(s).toLocaleDateString("en-IN", {
              timeZone: "Asia/Kolkata",
              day: "numeric",
              month: "short",
            });
          return (
            <React.Fragment key={e.id}>
              {(!i || date(list[i - 1].at) !== date(e.at)) && (
                <div className="date">
                  {date(e.at) === date(new Date().toISOString())
                    ? "Today"
                    : date(e.at)}{" "}
                  · IST
                </div>
              )}
              <div className={"bubble " + (mine ? "mine" : "")}>
                <b>
                  {e.kind === "customer"
                    ? client
                      ? "You"
                      : r.name
                    : e.kind === "agent"
                      ? "Relay assistant"
                      : client
                        ? "Delivery desk"
                        : "You"}
                </b>
                <div dir="auto">{e.text}</div>
                <small>
                  {time(e.at)} {mine && <Check size={12} />}
                </small>
              </div>
            </React.Fragment>
          );
        })}
      {r.state === "new" && (
        <p className="empty">This report has not been contacted.</p>
      )}
    </div>
  );
}
function Metrics({ rows }: { rows: Row[] }) {
  let closed = rows.filter((r) => r.resolved);
  let times = closed
    .map((r) => (Date.parse(r.resolved) - Date.parse(r.failed)) / 60000)
    .sort((a, b) => a - b);
  let median = times.length
    ? Math.round(
        (times[Math.floor(times.length / 2)] +
          times[Math.floor((times.length - 1) / 2)]) /
          2,
      ) + "m"
    : "—";
  let corrected = new Set(rows.filter((r) => r.corrected).map((r) => r.awb))
    .size;
  const numbers = [
    [
      MessagesSquare,
      "Contacted",
      rows.filter((r) => r.contact).length,
      "Opening available · " + rows.filter((r) => r.reply).length + " replies",
    ],
    [ShieldCheck, "Resolved", closed.length, "Verified terminal outcomes"],
    [Truck, "Corrections", corrected, "Distinct shipments updated"],
    [HandHeart, "Rescued", "—", "Delivery evidence unavailable"],
    [Timer, "Median time", median, "Failure to verified resolution"],
  ] as const;
  return (
    <section className="metrics">
      {numbers.map(([Icon, name, note, desc]) => (
        <div
          key={name}
          title={
            desc +
            ". All loaded reports matching filters. No delivery feed for a mature shipment denominator."
          }
        >
          <span>
            <Icon size={18} />
          </span>
          <div>
            <label>{name === "Rescued" ? "Rescued %" : name}</label>
            <strong>{note}</strong>
          </div>
        </div>
      ))}
    </section>
  );
}
function Customer({
  row: r,
  run,
  busy,
}: {
  row: Detail;
  run: (fn: () => Promise<any>) => void;
  busy: boolean;
}) {
  let [text, set] = useState("");
  const silent = r.state === "silent";
  function send(t: string) {
    if (!t.trim() || busy) return;
    run(async () => {
      await api("case/" + r.ref + "/message", { text: t });
      set("");
    });
  }
  const days = Array.from(
    { length: 4 },
    (_, i) => new Date(new Date().getTime() + 19800000 + 86400000 * i),
  ).filter((d) => d.getUTCDay() !== 0);
  const opt =
    r.state === "offered"
      ? ["Yes", "No"]
      : r.reason === "COD_NOT_READY"
        ? ["Prepaid", "Tomorrow morning"]
        : r.reason === "CUSTOMER_REFUSED"
          ? ["Return it", "Tomorrow afternoon"]
          : ["Morning", "Afternoon", "Evening"];
  return (
    <main className="phone">
      <header>
        <Mark />
        <div>
          <h2>{r.brand}</h2>
          <small>
            {r.owner === "bot" ? "Delivery support" : "Delivery desk"} ·{" "}
            {langs[r.lang]}
          </small>
        </div>
        <ShieldCheck />
      </header>
      <div className="parcel">
        <Package size={19} />
        <b>{r.awb}</b> · {r.city} <span>{reasons[r.reason]}</span>
      </div>
      <Thread row={r} client />
      {silent ? (
        <p className="empty">Opted out</p>
      ) : (
        <>
          {r.owner !== "bot" ? (
            <div className="hint">
              A delivery specialist has this conversation.
            </div>
          ) : (
            <div className="quick">
              {r.state !== "done" &&
                opt.map((x) => (
                  <button
                    key={x}
                    onClick={() =>
                      send(
                        text.trim() &&
                          ["Morning", "Afternoon", "Evening"].includes(x)
                          ? text.trim() + " " + x
                          : x,
                      )
                    }
                    disabled={busy}
                  >
                    {x}
                  </button>
                ))}
              {r.state !== "done" &&
                days.map((d) => (
                  <button
                    key={d.getTime()}
                    onClick={() => set(d.toISOString().slice(0, 10) + " ")}
                  >
                    <CalendarDays size={14} />
                    {d.toLocaleDateString("en-IN", {
                      day: "numeric",
                      month: "short",
                      timeZone: "UTC",
                    })}
                  </button>
                ))}
              <button onClick={() => send("Request a person")}>
                <Headphones size={15} />
                Get help
              </button>
            </div>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send(text);
            }}
          >
            <input
              aria-label="Message"
              placeholder="Type a message"
              value={text}
              maxLength={2000}
              onChange={(e) => set(e.target.value)}
            />
            <button
              className="primary"
              aria-label="Send message"
              disabled={busy || !text.trim()}
            >
              {busy ? <LoaderCircle className="spin" /> : <Send size={19} />}
            </button>
          </form>
        </>
      )}
    </main>
  );
}
const defaults: Policy = {
  tone: "warm",
  actions: ["reattempt", "address_update", "prepaid", "rto"],
  languages: Object.keys(langs),
};
function Settings({
  row,
  initial,
  save,
  close,
}: {
  row: Detail;
  initial: Policy;
  save: (s: Policy) => void;
  close: () => void;
}) {
  const [policy, set] = useState(initial);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog ref={dialog} onCancel={close}>
      <div className="line">
        <h2>{row.brand}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      <p>
        These settings apply to this brand in your workspace. Opt-out is always
        available.
      </p>
      <label>
        Opening tone
        <select
          value={policy.tone}
          onChange={(e) => set({ ...policy, tone: e.target.value })}
        >
          <option value="warm">Warm</option>
          <option value="brief">Brief</option>
        </select>
      </label>
      {(["languages", "actions"] as const).map((k) => (
        <fieldset key={k}>
          <legend>{nice(k)}</legend>
          {defaults[k].map((x) => (
            <label key={x}>
              <input
                type="checkbox"
                checked={policy[k].includes(x)}
                onChange={(e) =>
                  set({
                    ...policy,
                    [k]: e.target.checked
                      ? [...policy[k], x]
                      : policy[k].filter((v) => v !== x),
                  })
                }
              />
              {langs[x] || nice(x)}
            </label>
          ))}
        </fieldset>
      ))}
      <button
        className="primary"
        disabled={!policy.languages.length}
        onClick={() => save(policy)}
      >
        Save settings
      </button>
    </dialog>
  );
}

function Evidence({ demo }: { demo: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [data, set] = useState<Record<string, number | string | null>>({});
  const [msg, info] = useState("");
  async function load() {
    dialog.current?.showModal();
    info("Loading…");
    try {
      set(await api("impact"));
      info("");
    } catch {
      info("Summary unavailable. Close and retry.");
    }
  }
  const value = (k: string, suffix = "") =>
    data[k] == null ? "—" : Number(Number(data[k]).toFixed(1)) + suffix;
  const fields = [
    ["Reports / shipments", value("cases") + " / " + value("shipments")],
    ["Fresh / backlog", value("fresh") + " / " + value("backlog")],
    ["Contacted / replied", value("contacted") + " / " + value("replies")],
    [
      "Within 30 min · fresh",
      value("timely") +
        " / " +
        value("fresh") +
        " · " +
        value("outreach_pct", "%"),
    ],
    ["Resolved · verified terminal", value("resolved")],
    [
      "Median / p90 resolution",
      value("median_minutes", "m") + " / " + value("p90_minutes", "m"),
    ],
    ["Oldest unresolved", value("oldest_open_minutes", "m")],
    ["Reminders / handoffs", value("reminded") + " / " + value("handoffs")],
    ["Median wait for takeover", value("median_handoff_minutes", "m")],
    ["Opt-outs / polite closures", value("opt_outs") + " / " + value("closed")],
    [
      "Correction proxy",
      value("accepted") +
        " / " +
        value("shipments") +
        " · " +
        value("proxy_pct", "%"),
    ],
    ["Rescued · delivered after change", value("rescue_pct", "%")],
    ["First retry success", value("first_retry_pct", "%")],
    ["Mature outcome coverage", value("coverage_pct", "%")],
    ["Unknown mature outcomes", data.mature ? value("unknown") : "—"],
    ["Returns · mature failed cohort", value("failed_cohort_rto_pct", "%")],
    ["Cost per accepted correction", value("cost_per_correction", " INR")],
    ["Cost per delivered rescue", value("cost_per_rescue", " INR")],
  ];
  return (
    <>
      <button className="light" aria-label="Outcome report" onClick={load}>
        <Activity size={17} />
        <span>Outcomes</span>
      </button>
      <dialog ref={dialog} className="report">
        <div className="line">
          <h2>Outcome report</h2>
          <button
            aria-label="Close report"
            onClick={() => dialog.current?.close()}
          >
            <X size={18} />
          </button>
        </div>
        {msg ? (
          <p>{msg}</p>
        ) : (
          <>
            <p>
              {demo ? "Simulation only" : "Operator workspace"} · All reports,
              independent of inbox filters. Snapshot from{" "}
              {new Date(String(data.start)).toLocaleString("en-IN", {
                timeZone: "Asia/Kolkata",
              })}{" "}
              through{" "}
              {new Date(String(data.end)).toLocaleString("en-IN", {
                timeZone: "Asia/Kolkata",
              })}{" "}
              IST.
            </p>
            <dl>
              {fields.map(([k, v]) => (
                <React.Fragment key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </React.Fragment>
              ))}
            </dl>
            <p>
              Fresh reports entered the workspace within 30 minutes of failure.
              The proxy counts distinct corrected shipments once. Delivery
              coverage, mature rescue rates and cost need downstream records. A
              dash means unavailable.
            </p>
          </>
        )}
      </dialog>
    </>
  );
}
function App() {
  const [queue, Q] = useState<Queue>(),
    [row, R] = useState<Detail>(),
    [selected, S] = useState(customer || ""),
    [error, E] = useState(""),
    [pending, P] = useState(false),
    [filters, F] = useState<Record<string, string>>({}),
    [search, B] = useState(""),
    [more, M] = useState(false),
    [panel, A] = useState("list"),
    [config, C] = useState(false),
    [reply, D] = useState("checking"),
    [notice, N] = useState("");
  const [limit, setLimit] = useState(100);
  const version = useRef(""),
    last = useRef(-1),
    seq = useRef(0);
  const rows = (queue?.rows || []).filter(
    (r) =>
      (r.name + " " + r.awb + " " + r.brand + " " + r.city)
        .toLowerCase()
        .includes(search.trim().toLowerCase()) &&
      Object.entries(filters).every(([k, v]) => !v || r[k as keyof Row] === v),
  );
  const active =
    customer || rows.find((r) => r.ref === selected)?.ref || rows[0]?.ref || "";
  const item = row?.ref === active ? row : undefined;
  async function refresh(force = false) {
    const id = ++seq.current;
    try {
      if (!token && !customer) {
        starting ??= api("sessions", { password: "" });
        token = (await starting).token;
        sessionStorage.setItem("session", token);
      }
      if (!token) throw Error("Open a fresh customer link.");
      const [list, detail] = await Promise.all([
        customer ? null : api("queue?since=" + version.current),
        active
          ? api("case/" + active + "?since=" + (force ? -1 : last.current))
          : null,
      ]);
      if (id !== seq.current) return;
      if (list && !list.same) {
        Q(list);
        version.current = list.version;
      }
      if (detail && !detail.same) {
        last.current = detail.last;
        R(detail);
      }
      E("");
    } catch (err) {
      if (id === seq.current) E((err as Error).message);
    }
  }
  useEffect(() => {
    last.current = -1;
    refresh(true);
    const interval = setInterval(() => {
      if (!document.hidden && token) refresh();
    }, 3000);
    return () => {
      clearInterval(interval);
      seq.current++;
    };
  }, [active]);
  async function run(fn: () => Promise<any>) {
    if (pending) return;
    P(true);
    N("");
    try {
      await fn();
      await refresh(true);
    } catch (e) {
      N((e as Error).message);
    } finally {
      P(false);
    }
  }
  const control = (action: string, text = "") =>
    run(() => api("case/" + active + "/control", { action, text }));
  const openLink = () => {
    const w = window.open("about:blank", "_blank");
    if (w) w.opener = null;
    run(async () => {
      try {
        const data = await api("case/" + active + "/link", {});
        const url = location.origin + "/#c/" + active + "/" + data.token;
        if (w) w.location.replace(url);
        else {
          await navigator.clipboard.writeText(url);
          N("Private link copied.");
        }
      } catch (e) {
        w?.close();
        throw e;
      }
    });
  };
  const alerts = (
    <>
      {(notice || error) && (
        <div role="alert" className="alert">
          {notice || error}
          <button
            aria-label="Dismiss or retry"
            onClick={() => {
              N("");
              if (error) location.reload();
            }}
          >
            <RefreshCw size={16} />
          </button>
        </div>
      )}
    </>
  );
  if (!queue && !item)
    return (
      <div className="loading">
        <Mark />
        {error || "Opening Relay…"}
        {error && <button onClick={() => location.reload()}>Retry</button>}
        {error && !customer && (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const pass = (
                e.currentTarget.elements.namedItem(
                  "password",
                ) as HTMLInputElement
              ).value;
              try {
                const data = await api("sessions", { password: pass });
                sessionStorage.setItem("session", data.token);
                location.reload();
              } catch (e) {
                E((e as Error).message);
              }
            }}
          >
            <input
              required
              type="password"
              name="password"
              placeholder="Operator secret"
            />
            <button className="primary">Sign in</button>
          </form>
        )}
      </div>
    );
  if (customer && item)
    return (
      <div className="recipient">
        {alerts}
        <Customer row={item} busy={pending} run={run} />
      </div>
    );
  function filter(k: string, label: string, map: Record<string, string>) {
    return (
      <select
        key={k}
        aria-label={label}
        value={filters[k] || ""}
        onChange={(e) => F({ ...filters, [k]: e.target.value })}
      >
        <option value="">{label}</option>
        {Object.entries(map).map(([v, name]) => (
          <option key={v} value={v}>
            {name}
          </option>
        ))}
      </select>
    );
  }
  const brands = [...new Set(queue?.rows.map((r) => r.brand))];
  const total = queue?.rows.length || 0;
  return (
    <>
      {alerts}
      <nav>
        <div className="logo">
          <Mark />
          relay
        </div>
        <span className="divider" />
        <span className="navtitle">Delivery operations</span>
        <div className="spacer" />
        <span className={"sync " + (error ? "bad" : "")}>
          <i />
          {error ? "Offline" : "Live"}
        </span>
        <button
          className="mode"
          title="Switch account"
          onClick={() => {
            const login = document.querySelector<HTMLDialogElement>("#login");
            login?.showModal();
          }}
        >
          {queue?.role === "demo" ? "Demo workspace" : "Operations"}
          <ChevronDown size={15} />
        </button>
        <span className="me">OP</span>
      </nav>
      <dialog id="login">
        <h2>Switch workspace</h2>
        <p>
          Use the configured operator secret or open a new isolated demo. The
          current session will close in this tab.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const input = e.currentTarget.elements.namedItem(
              "password",
            ) as HTMLInputElement;
            const pass = input.value;
            input.value = "";
            input.closest("dialog")?.close();
            run(async () => {
              const s = await api("sessions", { password: pass });
              sessionStorage.setItem("session", s.token);
              location.reload();
            });
          }}
        >
          <input
            name="password"
            type="password"
            placeholder="Operator secret"
          />
          <button className="primary">Sign in</button>
        </form>
        <button
          onClick={() => {
            sessionStorage.clear();
            location.reload();
          }}
        >
          New demo
        </button>
        <button
          onClick={() =>
            document.querySelector<HTMLDialogElement>("#login")?.close()
          }
        >
          Cancel
        </button>
      </dialog>
      <main className="desk">
        <div className="title">
          <div>
            <h1>Rescue desk</h1>
            <p>
              {queue?.role === "demo"
                ? "Synthetic shipments"
                : "Private shipments"}{" "}
              · All dates · {rows.length} matching reports
            </p>
          </div>
          <div className="actions">
            <Evidence demo={queue?.role === "demo"} />
            <button
              id="settings"
              className="light"
              disabled={!item}
              onClick={() => C(true)}
            >
              <Settings2 size={17} />
              Brand settings
            </button>
          </div>
        </div>
        <Metrics rows={rows} />
        <div className={"columns " + panel}>
          <aside className="queue">
            <div className="qtop">
              <div className="line">
                <h2>
                  Inbox <em>{rows.length}</em>
                </h2>
                <button
                  className={
                    more || Object.values(filters).some(Boolean) ? "tint" : ""
                  }
                  onClick={() => M(!more)}
                  aria-expanded={more}
                >
                  <Filter size={15} />
                  Filters
                </button>
              </div>
              <div className="search">
                <Search size={17} />
                <input
                  value={search}
                  aria-label="Search reports"
                  onChange={(e) => B(e.target.value)}
                  placeholder="Search name, AWB or city"
                />
                {search && (
                  <button aria-label="Clear search" onClick={() => B("")}>
                    <X size={14} />
                  </button>
                )}
              </div>
              {more && (
                <div className="filters">
                  {filter(
                    "state",
                    "Status",
                    Object.fromEntries(
                      [...new Set(queue?.rows.map((r) => r.state))].map((s) => [
                        s,
                        labels[s],
                      ]),
                    ),
                  )}
                  {filter(
                    "brand",
                    "Brand",
                    Object.fromEntries(brands.map((x) => [x, x])),
                  )}
                  {filter("reason", "Reason", reasons)}
                  {filter("lang", "Language", langs)}
                  {filter("owner", "Owner", owners)}
                  <button
                    onClick={() => {
                      F({});
                      B("");
                    }}
                  >
                    Reset
                  </button>
                </div>
              )}
            </div>
            <div className="scroll">
              {rows.slice(0, limit).map((r) => (
                <button
                  key={r.ref}
                  className={"case " + (r.ref === active ? "selected" : "")}
                  onClick={() => {
                    S(r.ref);
                    A("chat");
                  }}
                >
                  <Face row={r} />
                  <div>
                    <div className="line">
                      <strong>{r.name}</strong>
                      <small>{age(r.failed)}</small>
                    </div>
                    <p>
                      {r.brand} · {r.awb}
                    </p>
                    <div className="line">
                      <span>{reasons[r.reason]}</span>
                      <Badge row={r} />
                    </div>
                  </div>
                </button>
              ))}
              {!rows.length && (
                <div className="empty">
                  <Inbox />
                  <p>{total ? "No matching reports" : "No reports yet"}</p>
                  <button
                    onClick={() => {
                      F({});
                      B("");
                    }}
                  >
                    Clear filters
                  </button>
                </div>
              )}
              {rows.length > limit && (
                <button onClick={() => setLimit(limit + 100)}>
                  Show more reports ({rows.length - limit} remaining)
                </button>
              )}
            </div>
          </aside>
          {item ? (
            <>
              <section className="conversation">
                <header>
                  <button
                    className="mobile"
                    aria-label="Back to inbox"
                    onClick={() => A("list")}
                  >
                    <ArrowLeft />
                  </button>
                  <Face row={item} />
                  <div className="grow">
                    <h2>{item.name}</h2>
                    <small>
                      {item.brand} · {langs[item.lang]}
                    </small>
                  </div>
                  <button
                    title="Open customer chat"
                    disabled={pending || ["new", "silent"].includes(item.state)}
                    className="light preview"
                    onClick={openLink}
                  >
                    <MessageCircle size={16} />
                    <span>Customer view</span>
                    <ArrowUpRight size={14} />
                  </button>
                  <button
                    className="mobile"
                    aria-label="Details"
                    onClick={() => A("details")}
                  >
                    <History />
                  </button>
                </header>
                <div className="control">
                  <span>
                    <Activity size={15} />
                    {owners[item.owner]}
                  </span>
                  {item.state === "new" ? (
                    <button className="primary" onClick={() => control("open")}>
                      Start conversation
                    </button>
                  ) : (
                    !["silent", "done", "closed"].includes(item.state) && (
                      <button
                        disabled={
                          pending ||
                          item.state === "pending" ||
                          item.state === "uncertain"
                        }
                        className="primary"
                        onClick={() =>
                          control(item.owner === "human" ? "release" : "take")
                        }
                      >
                        <Headphones size={16} />
                        {item.owner === "human"
                          ? "Resume automation"
                          : "Take over"}
                      </button>
                    )
                  )}
                </div>
                <Thread row={item} />
                {item.owner === "human" &&
                !["silent", "closed", "done"].includes(item.state) ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      control("reply", reply);
                    }}
                  >
                    <select
                      aria-label="Approved reply"
                      value={reply}
                      onChange={(e) => D(e.target.value)}
                    >
                      {Object.entries(choices).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                    <button
                      disabled={pending}
                      className="primary"
                      aria-label="Send reply"
                    >
                      <Send size={17} />
                    </button>
                  </form>
                ) : (
                  <div className="hint">
                    <LockKeyhole size={15} />
                    {[
                      "pending",
                      "uncertain",
                      "done",
                      "silent",
                      "closed",
                    ].includes(item.state)
                      ? labels[item.state]
                      : "Take over to send an approved reply"}
                  </div>
                )}
              </section>
              <aside className="info">
                <div className="line">
                  <button
                    className="mobile"
                    aria-label="Back to conversation"
                    onClick={() => A("chat")}
                  >
                    <ArrowLeft />
                  </button>
                  <h2>Shipment</h2>
                  <Badge row={item} />
                </div>
                <div className="track">
                  <Package size={20} />
                  <div>
                    <b>{item.awb}</b>
                    <p>{item.brand}</p>
                  </div>
                </div>
                <dl>
                  {[
                    ["Reason", reasons[item.reason]],
                    ["Destination", item.city],
                    ["Payment at failure", item.payment],
                    ["Attempt", "#" + item.attempt],
                    ["Failed at", time(item.failed) + " IST"],
                    ["Language", langs[item.lang]],
                  ].map(([k, v]) => (
                    <React.Fragment key={k}>
                      <dt>{k}</dt>
                      <dd>{v}</dd>
                    </React.Fragment>
                  ))}
                </dl>
                {item.operations.map((o, i) => (
                  <div className="effect" key={i}>
                    <b>
                      {nice(o.action)} · {o.state}
                    </b>
                    <p>
                      {o.change} · {o.attempts} attempt(s)
                    </p>
                    <p>
                      Revision {o.revision} · Confirmed {time(o.confirmed)} IST
                    </p>
                    <p>
                      {o.finished
                        ? nice(o.state) + " " + time(o.finished) + " IST"
                        : "Awaiting verification"}
                    </p>
                  </div>
                ))}
                {item.state === "uncertain" && (
                  <button
                    className="light"
                    disabled={pending}
                    onClick={() => control("retry")}
                  >
                    <RefreshCw size={14} />
                    Request verification
                  </button>
                )}
                <div className="hist">
                  <h2>
                    <History size={17} />
                    Timeline
                  </h2>
                  <ol>
                    {[...item.events].reverse().map((e) => (
                      <li key={e.id}>
                        <span>
                          {nice(e.kind)}
                          {e.kind === "decision" ? " · " + nice(e.text) : ""}
                        </span>
                        <small>{time(e.at)}</small>
                      </li>
                    ))}
                  </ol>
                </div>
              </aside>
            </>
          ) : (
            <div className="empty blank">
              {rows.length
                ? "Loading conversation…"
                : "Select a report to see its conversation."}
              <button className="mobile" onClick={() => A("list")}>
                Back
              </button>
            </div>
          )}
        </div>
      </main>
      {config && item && (
        <Settings
          row={item}
          initial={queue?.brands[item.brand] || defaults}
          save={(s) =>
            run(async () => {
              await api("brand/" + active, s, "PUT");
              C(false);
              document.getElementById("settings")?.focus();
            })
          }
          close={() => {
            C(false);
            document.getElementById("settings")?.focus();
          }}
        />
      )}
    </>
  );
}
createRoot(root).render(<App />);
