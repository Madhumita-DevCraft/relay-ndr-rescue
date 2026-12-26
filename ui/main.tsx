import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter/index.css";
import {
  ArrowLeft,
  ArrowUpRight,
  CalendarDays,
  Check,
  ChevronDown,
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
    signal: AbortSignal.timeout(method === "GET" ? 15000 : 90000),
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    if (r.status === 404 && path.endsWith("/message"))
      throw Error(
        "This request changed. Review the latest message before confirming.",
      );
    if (r.status === 401 && token && path !== "sessions") {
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
  simulation: boolean;
  last: number;
  revision: number;
  receipt?: {
    action: string;
    date: string | null;
    slot: string | null;
    finished: string | null;
  };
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
  human: "With desk",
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
function Mark() {
  return (
    <svg
      className="mark"
      aria-hidden="true"
      viewBox="0 0 32 32"
      width="34"
      height="34"
      stroke="currentColor"
      strokeWidth="2.3"
      fill="none"
      strokeLinejoin="round"
    >
      <path d="M2 8.5 16 1.5 30 8.5V23L16 30.5 2 23Z M2 8.5 16 16 30 8.5 M16 16V30 M9 5 23 12.2V18" />
    </svg>
  );
}
function Van() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 102 72"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className="van"
    >
      <path strokeDasharray="4 3" d="M18 28Q19 7 60 11L78 12" />
      <path
        fill="#c1f77c"
        d="M80 29c-4-6-10-10-10-17a10 10 0 0 1 20 0c0 7-6 11-10 17Z"
      />
      <circle cx="80" cy="12" r="3" fill="currentColor" />
      <path d="M5 66h96M15 57V23h51v34Z" fill="white" />
      <path d="M66 34h17l11 13v10H66Z" fill="#c1f77c" />
      <path d="M72 39h9l6 8H72Z" fill="white" />
      <path d="M4 39h19M1 47h17M32 41h18m-7-7 7 7-7 7" />
      <g fill="currentColor">
        <circle cx="30" cy="58" r="7" />
        <circle cx="79" cy="58" r="7" />
      </g>
    </svg>
  );
}
const translate = (r: Row) => (s: string) =>
  s.split("|")[["en", "hinglish", "hi", "ta"].indexOf(r.lang)] ||
  s.split("|")[0];
const slotLabels = [
  "Morning|Subah|सुबह|காலை",
  "Afternoon|Dopahar|दोपहर|மதியம்",
  "Evening|Shaam|शाम|மாலை",
];
const locale = (r: Row) =>
  r.lang === "hi" ? "hi-IN" : r.lang === "ta" ? "ta-IN" : "en-IN";
const fmt = (d: string, l = "en-IN") =>
  new Date(d).toLocaleDateString(l, {
    day: "numeric",
    month: "short",
    weekday: "short",
    timeZone: "Asia/Kolkata",
  });
function ticket(r: Detail) {
  const v = r.receipt;
  if (r.state === "done" && v) return { kind: "verified", v } as const;
  return { kind: r.state } as const;
}
function Receipt({ r, client = false }: { r: Detail; client?: boolean }) {
  const t = client ? translate(r) : (x: string) => x.split("|")[0],
    state = ticket(r);
  if (!state.v) {
    const next: Record<string, string> = {
      offered:
        "Proposed change · waiting for confirmation|Pushti baaki hai|पुष्टि बाकी है|உறுதி தேவை",
      pending:
        "Confirmed · waiting for courier|Courier ka jawab baaki hai|कूरियर की पुष्टि बाकी है|கூரியர் உறுதி நிலுவையில் உள்ளது",
      uncertain:
        "Courier result unknown · needs review|Courier ka jawab nahi mila|कूरियर का जवाब नहीं मिला|கூரியர் பதில் தெரியவில்லை",
      silent: "Contact stopped|Messages band|संदेश बंद|செய்திகள் நிறுத்தப்பட்டன",
      closed: "Chat closed|Chat band hai|बातचीत समाप्त|உரையாடல் முடிந்தது",
      review: "Desk review requested|Team dekhegi|टीम जाँच करेगी|குழு சரிபார்க்கும்",
      new: "Start a conversation",
      done: "Conversation closed",
    };
    return (
      <div className={"notice " + r.state}>
        {t(
          next[r.state] ||
            (r.owner === "bot"
              ? "Waiting for the customer"
              : "Desk response needed"),
        )}
      </div>
    );
  }
  const { action, date, slot, finished } = state.v;
  const booking = action === "reattempt" && date && slot;
  const title = booking
    ? client
      ? "Delivery rescheduled|Delivery badal gayi|डिलीवरी तय हुई|விநியோகம் மாற்றப்பட்டது"
      : "Next attempt"
    : action === "prepaid"
      ? "Prepaid selected · payment unverified|Prepaid chuna, payment baaki|प्रीपेड चुना, भुगतान की पुष्टि बाकी|முன்பணம் தேர்வு, கட்டணம் உறுதியாகவில்லை"
      : action === "address_update"
        ? "Address updated|Pata badla|पता बदला गया|முகவரி மாற்றப்பட்டது"
        : "Return confirmed|Wapsi confirm|वापसी तय हुई|திருப்பி அனுப்ப உறுதி";
  return (
    <section className={"ticket " + (action === "rto" ? "neutral" : "")}>
      <div>
        <div>
          <b>{t(title)}</b>
          {booking && (
            <>
              <strong>{fmt(date, client ? locale(r) : "en-IN")}</strong>
              {t(
                slotLabels[["morning", "afternoon", "evening"].indexOf(slot)] ||
                  slot,
              )}
            </>
          )}
        </div>
        {booking && <Van />}
      </div>
      <footer>
        <ShieldCheck size={16} />
        {r.simulation
          ? t(
              "Demo · simulated courier|Demo · nakli courier|डेमो · सिमुलेशन|மாதிரி விநியோகம்",
            )
          : client
            ? t(
                "Confirmed by courier|Courier ne confirm kiya|कूरियर ने पुष्टि की|கூரியர் உறுதி செய்தது",
              )
            : "Verified by TMS"}
        {finished && (
          <time title={fmt(finished) + " IST"}>{time(finished)}</time>
        )}
      </footer>
    </section>
  );
}
function Thread({ row: r, client = false }: { row: Detail; client?: boolean }) {
  const node = useRef<HTMLDivElement>(null),
    bottom = useRef(true),
    [jump, J] = useState(false);
  const t = client ? translate(r) : (s: string) => s.split("|")[0];
  function down() {
    const n = node.current;
    if (n) n.scrollTop = n.scrollHeight;
    bottom.current = true;
    J(false);
  }
  React.useLayoutEffect(() => {
    if (bottom.current) down();
    else J(true);
  }, [r.last]);
  useEffect(() => {
    const n = node.current;
    if (!n) return;
    const observer = new ResizeObserver(() => {
      if (bottom.current) down();
    });
    observer.observe(n);
    return () => observer.disconnect();
  }, []);
  let prev = "";
  return (
    <div className="reading">
      <div
        ref={node}
        className="thread"
        tabIndex={0}
        aria-label="Conversation"
        onScroll={(e) => {
          const n = e.currentTarget;
          bottom.current = n.scrollHeight - n.scrollTop - n.clientHeight < 40;
          if (bottom.current) J(false);
        }}
      >
        {r.events
          .filter((e) => chatKinds.includes(e.kind))
          .map((e) => {
            const user = e.kind === "customer",
              out = client === user;
            const date = new Date(e.at).toLocaleDateString(
              client ? locale(r) : "en-IN",
              { timeZone: "Asia/Kolkata", dateStyle: "medium" },
            );
            const split = date !== prev;
            prev = date;
            return (
              <React.Fragment key={e.id}>
                {split && <div className="day">{date} · IST</div>}
                <article className={out ? "out" : ""}>
                  <small>
                    <b>
                      {user
                        ? client
                          ? t("You|Aap|आप|நீங்கள்")
                          : r.name.split(" ")[0]
                        : e.kind === "operator"
                          ? t(
                              "Delivery desk|Delivery team|डिलीवरी टीम|விநியோகக் குழு",
                            )
                          : "Relay"}
                    </b>{" "}
                    {time(e.at)}
                  </small>
                  <p>
                    {e.text === "Request a person"
                      ? t("Help requested|Madad maangi|मदद माँगी|உதவி கோரப்பட்டது")
                      : e.text}
                  </p>
                </article>
              </React.Fragment>
            );
          })}
        {r.state === "new" && (
          <div className="empty">
            Start the conversation to make the opening available.
          </div>
        )}
        {client &&
          [
            "done",
            "uncertain",
            "pending",
            "closed",
            "review",
            "silent",
          ].includes(r.state) && <Receipt r={r} client />}
      </div>
      {jump && (
        <button className="jump" onClick={down}>
          {t("New messages ↓|Naye messages ↓|नए संदेश ↓|புதிய செய்திகள் ↓")}
        </button>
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
          tabIndex={0}
          aria-label={
            name +
            " " +
            note +
            ". " +
            desc +
            ". Matching reports, all loaded dates."
          }
          data-help={desc + " · Matching reports, all dates"}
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
  const [text, set] = useState(""),
    [date, pick] = useState(""),
    [slot, choose] = useState(""),
    [edit, change] = useState(false);
  const today = () =>
    new Date(Date.now() + 19800000).toISOString().slice(0, 10);
  const [now, clock] = useState(today);
  useEffect(() => {
    const refreshDay = () => clock(today());
    const timer = setTimeout(
      refreshDay,
      Math.max(1, Date.parse(now) + 86400000 - 19800000 - Date.now() + 20),
    );
    document.addEventListener("visibilitychange", refreshDay);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", refreshDay);
    };
  }, [now]);
  useEffect(() => {
    pick("");
    choose("");
    change(false);
  }, [now, r.revision]);
  const days = Array.from(
    { length: 4 },
    (_, i) => new Date(Date.parse(now) + 86400000 * i),
  ).filter((x) => x.getUTCDay() !== 0);
  const t = translate(r),
    l = locale(r);
  const finished = ["silent", "done", "closed"].includes(r.state),
    human = r.owner !== "bot",
    active = !human && !finished && ["open", "offered"].includes(r.state),
    offered = r.state === "offered";
  function send(s: string) {
    if (busy || !s.trim()) return;
    run(async () => {
      await api("case/" + r.ref + "/message", {
        text: s,
        revision: r.revision,
      });
      if (s === text) set("");
    });
  }
  const plan =
    active &&
    (!offered || edit) &&
    (edit ||
      ["CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED"].includes(
        r.reason,
      ));
  const help = t("Get help|Madad|सहायता|உதவி");
  const sendLabel = t("Send message|Bhejein|भेजें|அனுப்பு");
  return (
    <main className="phone" lang={r.lang === "hinglish" ? "hi-Latn" : r.lang}>
      <header>
        <Mark />
        <div className="grow">
          <h2>{r.brand}</h2>
          <small>
            {t("Delivery support|Delivery madad|डिलीवरी सहायता|விநியோக உதவி")} ·
            Relay
          </small>
        </div>
        {!human && !finished && !["pending", "uncertain"].includes(r.state) && (
          <button
            disabled={busy}
            aria-label={help}
            onClick={() => send("Request a person")}
          >
            <Headphones size={16} />
            {help}
          </button>
        )}
      </header>
      <div className="parcel">
        <Package size={16} />
        <code>{r.awb}</code> · {r.city}
        <span>
          {r.payment === "COD"
            ? t(
                "Cash on delivery|Delivery par cash|डिलीवरी पर नकद|விநியோகத்தில் பணம்",
              )
            : r.payment}
        </span>
      </div>
      <Thread row={r} client />
      {human && !finished && (
        <div className="hint">
          {t(
            "A delivery specialist has this conversation.|Team aapki madad karegi.|डिलीवरी टीम आपकी मदद करेगी।|விநியோகக் குழு உதவும்.",
          )}
        </div>
      )}
      {active && (
        <div className="options">
          {plan ? (
            <div className="schedule">
              <b>
                {t(
                  "Choose a delivery day|Din chunein|डिलीवरी का दिन चुनें|விநியோக நாளைத் தேர்வு செய்யவும்",
                )}
              </b>
              <div>
                {days.map((d) => {
                  const iso = d.toISOString().slice(0, 10);
                  return (
                    <button
                      key={iso}
                      disabled={busy}
                      aria-pressed={iso === date}
                      onClick={() => pick(iso)}
                    >
                      {iso === now
                        ? t("Today|Aaj|आज|இன்று")
                        : d.toLocaleString(l, {
                            weekday: "short",
                            timeZone: "UTC",
                          })}
                      <strong>
                        {d.toLocaleDateString(l, {
                          day: "numeric",
                          month: "short",
                          timeZone: "UTC",
                        })}
                      </strong>
                    </button>
                  );
                })}
              </div>
              <b>{t("Time of day|Samay|समय|நேரம்")}</b>
              <div>
                {slotLabels.map((s) => (
                  <button
                    key={s}
                    disabled={busy}
                    aria-pressed={slot === s}
                    onClick={() => choose(s)}
                  >
                    {t(s)}
                  </button>
                ))}
              </div>
              <p>
                {t(
                  "No Sunday deliveries. Review before booking.|Sunday ko delivery nahi. Pehle check karein.|रविवार को डिलीवरी नहीं। पहले जाँचें।|ஞாயிறு விநியோகம் இல்லை. முதலில் சரிபார்க்கவும்.",
                )}
              </p>
              <button
                className="primary"
                disabled={busy || !slot || !date}
                onClick={() => {
                  if (today() !== now) {
                    clock(today());
                    return;
                  }
                  send(date + " " + t(slot));
                }}
              >
                {t(
                  "Review delivery|Delivery check karein|विवरण जाँचें|விவரம் சரிபார்",
                )}{" "}
                →
              </button>
            </div>
          ) : (
            <div className="quick">
              {offered ? (
                <>
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => send(t("Yes|Haan|हाँ|ஆம்"))}
                  >
                    {t("Yes|Haan|हाँ|ஆம்")}
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => send(t("No|Nahi|नहीं|இல்லை"))}
                  >
                    {t("No|Nahi|नहीं|இல்லை")}
                  </button>
                </>
              ) : r.reason === "ADDRESS_ISSUE" ? (
                <small>
                  {t(
                    "Send house, street, landmark and PIN|Ghar, gali, landmark aur PIN bhejein|मकान, गली, पहचान और पिन भेजें|வீடு, தெரு, அடையாளம், அஞ்சல் குறியீடு அனுப்பவும்",
                  )}
                </small>
              ) : (
                <button
                  disabled={busy}
                  onClick={() =>
                    send(
                      r.reason === "COD_NOT_READY"
                        ? t("Prepaid|Prepaid|प्रीपेड|முன்பணம்")
                        : t(
                            "Return this order|Wapas bhej do|वापस भेजें|திருப்பி அனுப்பவும்",
                          ),
                    )
                  }
                >
                  {r.reason === "COD_NOT_READY"
                    ? t("Prepaid|Prepaid|प्रीपेड|முன்பணம்")
                    : t(
                        "Request return|Wapas bhejein|वापसी का अनुरोध|திருப்பி அனுப்பவும்",
                      )}
                </button>
              )}
              <button disabled={busy} onClick={() => change(true)}>
                {t("Change date|Din badlein|दिन बदलें|நாள் மாற்று")}
              </button>
            </div>
          )}
        </div>
      )}
      {r.state !== "silent" && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(text);
          }}
        >
          <input
            aria-label={t("Message|Message|संदेश|செய்தி")}
            placeholder={
              finished
                ? t(
                    "Closed · notes or STOP|Chat band · STOP|बातचीत बंद · STOP|முடிந்தது · STOP",
                  )
                : t("Type a message|Message likhein|संदेश लिखें|செய்தி எழுதவும்")
            }
            disabled={busy}
            value={text}
            maxLength={2000}
            onChange={(e) => set(e.target.value)}
          />
          <button
            className="primary"
            aria-label={sendLabel}
            disabled={busy || !text.trim()}
          >
            {busy ? <LoaderCircle className="spin" /> : <Send size={18} />}
          </button>
        </form>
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
    <dialog ref={dialog} onCancel={close} aria-label="Brand settings">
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
      <button className="primary" aria-label="Outcome report" onClick={load}>
        <Activity size={17} />
        <span>Outcomes</span>
      </button>
      <dialog ref={dialog} className="report" aria-label="Outcomes">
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
              {fields.map(([k, v], i) => (
                <React.Fragment key={k}>
                  {[0, 4, 10, 16].includes(i) && (
                    <dt className="group">
                      {
                        (
                          {
                            0: "Volume",
                            4: "Resolution",
                            10: "Delivery evidence",
                            16: "Incremental costs",
                          } as Record<number, string>
                        )[i]
                      }
                    </dt>
                  )}
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </React.Fragment>
              ))}
            </dl>
            <p>
              Fresh reports entered the workspace within 30 minutes of failure.
              The proxy counts distinct corrected shipments once. Delivery
              coverage, mature rescue rates and cost need downstream records.
              Cost includes model, channel, hosting and staff. A dash means
              unavailable.
            </p>
          </>
        )}
      </dialog>
    </>
  );
}
const CaseList = React.memo(function CaseList({
  rows,
  limit,
  active,
  choose,
}: {
  rows: Row[];
  limit: number;
  active: string;
  choose: (id: string) => void;
}) {
  return (
    <>
      {rows.slice(0, limit).map((r) => (
        <button
          key={r.ref}
          aria-pressed={r.ref === active}
          className={"case " + (r.ref === active ? "selected" : "")}
          onClick={() => {
            choose(r.ref);
          }}
        >
          <Face row={r} />
          <div>
            <div className="line">
              <strong>{r.name}</strong>
              <small title="Since failed attempt">{age(r.failed)} ago</small>
            </div>
            <p>
              {r.brand} · {reasons[r.reason]}
            </p>
            <div className="line">
              <Badge row={r} />
            </div>
          </div>
        </button>
      ))}
    </>
  );
});
function App() {
  const chooseCase = React.useCallback((id: string) => {
    S(id);
    A("chat");
  }, []);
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
  const [tab, T] = useState(0);
  const [limit, setLimit] = useState(100);
  const version = useRef(""),
    last = useRef(-1),
    seq = useRef(0);
  const rows = React.useMemo(
    () =>
      (queue?.rows || []).filter(
        (r) =>
          (tab === 0 ||
            (tab === 1
              ? r.owner === "desk" ||
                ["new", "review", "uncertain"].includes(r.state)
              : r.owner === "human")) &&
          (r.name + " " + r.awb + " " + r.brand + " " + r.city)
            .toLowerCase()
            .includes(search.trim().toLowerCase()) &&
          Object.entries(filters).every(
            ([k, v]) => !v || r[k as keyof Row] === v,
          ),
      ),
    [queue, filters, search, tab],
  );
  const active =
    customer || rows.find((r) => r.ref === selected)?.ref || rows[0]?.ref || "";
  const item = row?.ref === active ? row : undefined;
  const fetching = useRef(false);
  const latest = useRef(active);
  latest.current = active;
  async function refresh(force = false) {
    const id = ++seq.current;
    fetching.current = true;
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
    } finally {
      if (id === seq.current) fetching.current = false;
    }
  }
  useEffect(() => {
    last.current = -1;
    refresh(true);
    const interval = setInterval(() => {
      if (!document.hidden && token && !fetching.current) refresh();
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
      if (latest.current === active) await refresh(true);
    } catch (e) {
      N((e as Error).message);
      if (latest.current === active) await refresh(true);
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
              aria-label="Operator secret"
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
          {error ? "Updates paused" : "Connected"}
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
      <dialog id="login" aria-label="Switch workspace">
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
      <main className="workspace">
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
          <Metrics rows={rows} />
          <div className="actions">
            <button
              id="settings"
              aria-label="Brand settings"
              className="light"
              disabled={!item}
              onClick={() => C(true)}
            >
              <Settings2 size={17} />
              <span>Brand settings</span>
            </button>
            <Evidence demo={queue?.role === "demo"} />
          </div>
        </div>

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
              <div className="tabs">
                {["All cases", "Needs attention", "With desk"].map((s, i) => (
                  <button key={s} aria-pressed={tab === i} onClick={() => T(i)}>
                    {s}
                  </button>
                ))}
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
                      T(0);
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
              <CaseList
                rows={rows}
                limit={limit}
                active={active}
                choose={chooseCase}
              />
              {!rows.length && (
                <div className="empty">
                  <Inbox />
                  <p>{total ? "No matching reports" : "No reports yet"}</p>
                  <button
                    onClick={() => {
                      T(0);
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
                      {item.brand} · {langs[item.lang]} · {item.city}
                    </small>
                  </div>
                  <button
                    title="Open customer chat"
                    aria-label="Customer view"
                    disabled={pending || ["new", "silent"].includes(item.state)}
                    className="light preview"
                    onClick={openLink}
                  >
                    <MessageCircle size={16} />
                    <span>Customer view</span>
                    <ArrowUpRight size={14} />
                  </button>
                  <button
                    className="drawer"
                    aria-label="Details"
                    onClick={() => {
                      A("details");
                      requestAnimationFrame(() =>
                        document
                          .querySelector<HTMLButtonElement>(".info .drawer")
                          ?.focus(),
                      );
                    }}
                  >
                    <History />
                  </button>
                </header>
                {!["silent", "closed", "done"].includes(item.state) && (
                  <div className="control">
                    <span>
                      <Activity size={15} />
                      {owners[item.owner]}
                    </span>
                    {item.state === "new" ? (
                      <button
                        className="primary"
                        onClick={() => control("open")}
                      >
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
                )}
                <Thread key={item.ref} row={item} />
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
                      ? item.receipt
                        ? nice(item.receipt.action) +
                          " verified · Conversation closed"
                        : labels[item.state]
                      : "Take over to send an approved reply"}
                  </div>
                )}
              </section>
              <aside className="info">
                <div className="line">
                  <button
                    className="drawer"
                    aria-label="Back to conversation"
                    onClick={() => {
                      A("chat");
                      requestAnimationFrame(() =>
                        document
                          .querySelector<HTMLButtonElement>("header .drawer")
                          ?.focus(),
                      );
                    }}
                  >
                    <ArrowLeft />
                  </button>
                  <h2>Shipment</h2>
                  <code>{item.awb}</code>
                </div>
                <Receipt r={item} />
                <dl>
                  {[
                    ["Brand", item.brand],
                    ["Reason", reasons[item.reason]],
                    ["Destination", item.city],
                    ["Payment at failure", item.payment],
                    ["Attempt", "#" + item.attempt],
                    [
                      "Failed at",
                      fmt(item.failed) + " · " + time(item.failed) + " IST",
                    ],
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
                    Timeline · IST
                  </h2>
                  <ol>
                    {[...item.events].reverse().map((e) => (
                      <li key={e.id}>
                        <i>
                          {e.kind === "verified" ? (
                            <Check />
                          ) : e.kind === "decision" ? (
                            <CalendarDays />
                          ) : e.kind === "customer" ? (
                            <MessageCircle />
                          ) : e.kind === "agent" ? (
                            <Send />
                          ) : (
                            <Package />
                          )}
                        </i>
                        <span>
                          {(
                            {
                              opened: "Conversation opened",
                              agent: "Relay replied",
                              customer: "Customer replied",
                              attempt: "Courier request",
                              verified: "Courier change verified",
                              take: "Taken over",
                              release: "Automation resumed",
                            } as Record<string, string>
                          )[e.kind] || nice(e.kind)}
                          {e.kind === "decision" ? " · " + nice(e.text) : ""}
                        </span>
                        <small title={fmt(e.at)}>{time(e.at)}</small>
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
          key={item.brand}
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
