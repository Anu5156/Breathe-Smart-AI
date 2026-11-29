"""E1 multi-agent orchestrator.

Supervisor (router) -> 1-3 specialist agents (each with its own tools, run in parallel) -> synthesiser.
Numbers come only from tools; the LLM plans and explains. Every step is returned as a trace.
Without a Gemini key the same pipeline runs in offline mode with deterministic tool calls and templates.
"""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from .. import db
from . import airdata, forecaster, impact, indoor, iot, llm, rag, risk, routes

# ------------------------------------------------------------------ tools
TOOL_DECLS = {
    "get_air_quality": {
        "description": "Current AQI, band, dominant pollutant, pollutant levels and weather at the user's location.",
        "parameters": {"type": "object", "properties": {}},
    },
    "get_weather": {
        "description": "Live weather at the user's location: now (sky, temperature, feels-like, humidity, wind, rain, "
        "UV, visibility), next hours, today and tomorrow, and how the weather affects the air. Use for "
        "any question about weather, temperature, rain, fog, wind or 'today'.",
        "parameters": {"type": "object", "properties": {}},
    },
    "get_forecast": {
        "description": "ML forecast of AQI and PM2.5 for the next hours, daily summary and smog-episode probability.",
        "parameters": {
            "type": "object",
            "properties": {"hours": {"type": "integer", "description": "Hours ahead, 1-72"}},
        },
    },
    "find_clean_windows": {
        "description": "Find the cleanest time windows today/tomorrow for an outdoor activity.",
        "parameters": {
            "type": "object",
            "properties": {
                "duration_hours": {"type": "integer"},
                "earliest_hour": {"type": "integer"},
                "latest_hour": {"type": "integer"},
            },
        },
    },
    "search_knowledge": {
        "description": "Search trusted guidance (CPCB AQI, WHO 2021, GRAP, health, indoor air, sustainable living). "
        "Returns passages with sources to cite.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
    "get_family": {
        "description": "List family members with age, protection mode, health conditions, outdoor hours and commute.",
        "parameters": {"type": "object", "properties": {}},
    },
    "assess_member": {
        "description": "Personal risk score, mask advice and outdoor limit for one family member.",
        "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    },
    "indoor_status": {
        "description": "Latest indoor sensor readings per room, indoor/outdoor ratio and today's window open/close "
        "plan.",
        "parameters": {"type": "object", "properties": {}},
    },
    "size_purifier": {
        "description": "Required purifier CADR for a room volume in cubic metres.",
        "parameters": {
            "type": "object",
            "properties": {"room_volume_m3": {"type": "number"}},
            "required": ["room_volume_m3"],
        },
    },
    "trip_impact": {
        "description": "CO2, exposure, time and money for a trip by a mode compared with a baseline mode.",
        "parameters": {
            "type": "object",
            "properties": {
                "km": {"type": "number"},
                "mode": {
                    "type": "string",
                    "description": "walk, cycle, metro, bus, two_wheeler, carpool, petrol_car, ev_car",
                },
                "baseline_mode": {"type": "string"},
            },
            "required": ["km", "mode"],
        },
    },
    "what_if_impact": {
        "description": "Annual CO2 change for lifestyle changes using the user's profile.",
        "parameters": {
            "type": "object",
            "properties": {
                "wfh_days": {"type": "integer"},
                "switch_km_week": {"type": "number"},
                "switch_to": {"type": "string"},
                "kwh_cut_pct": {"type": "number"},
                "induction": {"type": "boolean"},
                "waste_cut_pct": {"type": "number"},
                "carpool": {"type": "boolean"},
            },
        },
    },
    "compare_routes": {
        "description": "Compare routes between two places by pollution exposure, time and CO2.",
        "parameters": {
            "type": "object",
            "properties": {
                "from_place": {"type": "string"},
                "to_place": {"type": "string"},
                "mode": {"type": "string"},
            },
            "required": ["from_place", "to_place"],
        },
    },
    "community_reports": {
        "description": "Recent citizen pollution reports nearby with AI labels and status.",
        "parameters": {"type": "object", "properties": {}},
    },
}

AGENTS = {
    "air_analyst": {
        "name": "Air Analyst",
        "tools": ["get_air_quality", "get_weather", "get_forecast", "find_clean_windows", "search_knowledge"],
        "role": "You analyse current air quality and forecasts and explain why air is clean or polluted (weather, "
        "sources).",
    },
    "health_guardian": {
        "name": "Health Guardian",
        "tools": ["get_family", "assess_member", "find_clean_windows", "get_air_quality", "search_knowledge"],
        "role": "You protect each family member (children, elderly, outdoor workers, people with asthma) with specific "
        "precautions.",
    },
    "indoor_advisor": {
        "name": "Indoor Advisor",
        "tools": ["indoor_status", "size_purifier", "get_forecast", "search_knowledge"],
        "role": "You improve indoor air: window timing, ventilation, purifiers, cooking and dust.",
    },
    "routine_planner": {
        "name": "Routine Planner",
        "tools": ["get_weather", "get_forecast", "find_clean_windows", "get_family", "trip_impact"],
        "role": "You plan pollution-aware, low-emission daily routines with concrete times.",
    },
    "route_agent": {
        "name": "Route Agent",
        "tools": ["compare_routes", "trip_impact", "get_forecast"],
        "role": "You find low-exposure, low-emission routes and departure times.",
    },
    "impact_explainer": {
        "name": "Impact Explainer",
        "tools": ["trip_impact", "what_if_impact", "search_knowledge"],
        "role": "You quantify and explain the environmental impact of choices in plain words.",
    },
    "community_coordinator": {
        "name": "Community Coordinator",
        "tools": ["community_reports", "search_knowledge"],
        "role": "You summarise local reports and suggest community clean-air actions.",
    },
}

KEYWORDS = {
    "air_analyst": r"aqi|air|pollut|smog|forecast|tomorrow|today|why|pm2|pm10|weather|wind|safe|outside|outdoor"
    r"|rain|temperature|hot|cold|fog|humid|sunny|cloud|umbrella",
    "health_guardian": r"child|kid|son|daughter|mother|father|grand|elder|old|asthma|heart|pregnan|health|family"
    r"|school|mask|cough|breath|meera|kamala|rahul|anita",
    "indoor_advisor": r"indoor|home|room|window|ventilat|purifier|filter|kitchen|cook|dust|co2|humid|inside",
    "routine_planner": r"plan|routine|schedule|morning|evening|exercise|jog|walk|run|yoga|day",
    "route_agent": r"route|commute|travel|drive|go to|from .* to|metro|bus|cycle|bike",
    "impact_explainer": r"impact|carbon|co2 saved|emission|footprint|sustainab|green|save|wfh|work from "
    r"home|electric|waste",
    "community_coordinator": r"community|report|neighbo|burning|garbage|construction|campaign|volunteer|rwa",
}


class Toolbox:
    def __init__(self, lat: float, lon: float) -> None:
        self.lat, self.lon = lat, lon
        self.sources = []

    def __call__(self, name: str, args: dict | None) -> dict:
        fn = getattr(self, name, None)
        if not fn:
            return {"error": f"unknown tool {name}"}
        return fn(**{k: v for k, v in (args or {}).items() if v is not None})

    def get_air_quality(self) -> dict:
        c = airdata.current(self.lat, self.lon)
        return {k: c[k] for k in ("aqi", "dominant", "trend_3h", "weather", "avg_24h_pm25", "source", "simulated")} | {
            "band": c["band"]["name"],
            "health": c["band"]["health"],
            "pollutants": {p["name"]: p["value"] for p in c["pollutants"]},
        }

    def get_weather(self) -> dict:
        from . import weather

        return weather.snapshot(self.lat, self.lon)

    def get_forecast(self, hours: int = 24) -> dict:
        hours = max(1, min(int(hours), 72))
        f = forecaster.forecast(self.lat, self.lon)
        step = 1 if hours <= 6 else 3
        return {
            "hourly": [{"t": h["time"][5:16], "aqi": h["aqi"]} for h in f["hourly"][:hours:step]],
            "daily": [{k: d[k] for k in ("date", "aqi", "band")} for d in f["daily"]],
            "smog_episode": {
                "level": f["smog"]["level"],
                "p_very_poor": f["smog"]["very_poor"]["probability"],
                "p_severe": f["smog"]["severe"]["probability"],
            },
            "model_mae_1h": f["metrics"]["mae_1h"],
            "baseline_mae_1h": f["metrics"]["baseline_mae_1h"],
        }

    def find_clean_windows(self, duration_hours: int = 2, earliest_hour: int = 6, latest_hour: int = 21) -> dict:
        return forecaster.clean_windows(self.lat, self.lon, int(duration_hours), int(earliest_hour), int(latest_hour))

    def search_knowledge(self, query: str) -> dict:
        res = rag.search(query, k=2)
        out = []
        for r in res:
            sid = f"S{len(self.sources) + 1}"
            self.sources.append({"id": sid, "doc": r["doc"], "section": r["section"], "source": r["source"]})
            out.append(
                {"id": sid, "title": f"{r['doc']} — {r['section']}", "text": r["text"][:500], "source": r["source"]}
            )
        return {"passages": out}

    def get_family(self) -> dict:
        return {
            "members": db.rows(
                "SELECT id, name, relation, age, mode, conditions, outdoor_hours, commute_mode,"
                " commute_km, school_or_work FROM members"
            )
        }

    def assess_member(self, name: str) -> dict:
        m = db.one("SELECT * FROM members WHERE lower(name)=lower(?)", (name,)) or db.one(
            "SELECT * FROM members WHERE lower(relation)=lower(?)", (name,)
        )
        if not m:
            return {"error": f"No family member called {name}"}
        aqi = airdata.current(self.lat, self.lon)["aqi"]
        day_aqi, peak = risk._today(self.lat, self.lon)
        r = risk.member_risk(m, aqi, day_aqi, peak)
        return {
            k: r[k]
            for k in (
                "name",
                "mode_label",
                "score",
                "level",
                "outdoor_ok",
                "outdoor_limit_aqi",
                "mask",
                "tips",
                "why",
                "conditions_found",
                "formula",
            )
        } | {"age": m["age"], "conditions": m["conditions"]}

    def indoor_status(self) -> dict:
        rooms = iot.latest(self.lat, self.lon)
        f = forecaster.forecast(self.lat, self.lon)
        avg_in = sum(r["pm25"] for r in rooms["rooms"]) / max(len(rooms["rooms"]), 1)
        plan = indoor.window_plan(f["hourly"], avg_in)
        return {
            "rooms": rooms["rooms"],
            "outdoor_pm25": rooms["outdoor_pm25"],
            "simulated": rooms["simulated"],
            "best_ventilation_hour": plan["best_hour"],
            "rule": plan["rule"],
            "next_hours": [{"time": h["time"][11:16], "action": h["action"]} for h in plan["hours"][:12]],
        }

    def size_purifier(self, room_volume_m3: float) -> dict:
        return indoor.purifier_size(float(room_volume_m3))

    def trip_impact(self, km: float, mode: str, baseline_mode: str = "petrol_car") -> dict:
        aqi = airdata.current(self.lat, self.lon)["aqi"]
        return impact.trip(float(km), mode, baseline_mode, aqi)

    def what_if_impact(self, **changes: float | bool | str) -> dict:
        return impact.what_if(db.get_setting("profile", {}), changes)

    def compare_routes(self, from_place: str, to_place: str, mode: str = "petrol_car") -> dict:
        a, b = routes.geocode(from_place), routes.geocode(to_place)
        if not a or not b:
            return {"error": "Could not find one of the places. Ask the user to use the map in Pollution Map."}
        r = routes.compare(a, b, mode, self.lat, self.lon)
        return {
            "routes": [
                {k: x[k] for k in ("id", "km", "minutes", "avg_aqi", "exposure", "exposure_saving_pct", "co2_kg")}
                for x in r["routes"]
            ],
            "modes": r["modes"],
        }

    def community_reports(self) -> dict:
        return {
            "reports": db.rows(
                "SELECT kind, description, ai_label, ai_confidence, status, created_at FROM reports"
                " ORDER BY created_at DESC LIMIT 12"
            )
        }


# ------------------------------------------------------------------ pipeline
def _context(lat: float, lon: float) -> str:
    p = db.get_setting("profile", {})
    loc = db.location()
    fam = db.rows("SELECT name, relation, age, mode, conditions FROM members")
    return (
        f"User: {p.get('name', 'user')} in {loc.get('city')} ({lat:.3f},{lon:.3f}). Home: {p.get('home_type')}. "
        f"Vehicle: {p.get('vehicle')}, {p.get('car_km_per_week')} car-km/week. Cooking fuel: {p.get('cooking_fuel')}. "
        f"Family: "
        + "; ".join(f"{m['name']} ({m['relation']}, {m['age']}, {m['mode']}, {m['conditions']})" for m in fam)
    )


def route_keywords(message: str) -> tuple[list[str], str]:
    """Pick up to two agents by keywords (used on the Groq free tier and offline)."""
    text = message.lower()
    scores = {k: len(re.findall(p, text)) for k, p in KEYWORDS.items()}
    picked = [k for k, s in sorted(scores.items(), key=lambda x: -x[1]) if s > 0][:2] or ["air_analyst"]
    return picked, "Keyword routing"


def _lean_chat(
    message: str, hist_text: str, picked: list[str], ctx: str, tools: Toolbox, lang: str, trace: list[dict], t0: float
) -> dict:
    """One combined agent: the picked specialists' roles and tools in a single function-calling loop
    that also writes the final answer. About 3 model calls instead of 6+."""
    names = []
    for p in picked:
        for n in AGENTS[p]["tools"]:
            if n not in names:
                names.append(n)
    decls = []
    for n in names[:6]:
        d = {"name": n, "description": TOOL_DECLS[n]["description"]}
        if TOOL_DECLS[n]["parameters"].get("properties"):
            d["parameters"] = TOOL_DECLS[n]["parameters"]
        decls.append(d)
    roles = " ".join(f"As {AGENTS[p]['name']}: {AGENTS[p]['role']}" for p in picked)
    system = (
        f"You are BreatheSmart AI, a clean-air assistant for Indian families. {roles}\n"
        "Call tools to get facts; never invent numbers. Use search_knowledge for health or policy facts and cite "
        "them as [S1], [S2]. Then write the final reply to the user:\n"
        f"- in {llm.LANG_NAMES.get(lang, 'English')}; lead with the direct answer, then short actions with times;\n"
        "- add a line starting 'Impact:' when a choice changes exposure or emissions;\n"
        "- simple markdown, under 200 words.\n"
        f"Context: {ctx}"
    )
    q = f"{hist_text[-600:]}\nuser: {message}" if hist_text else message
    t1 = time.time()
    text, calls = llm.run_tools(system, [{"role": "user", "parts": [{"text": q}]}], decls, tools, max_steps=3)
    if not text:
        raise llm.LLMUnavailable("empty answer")
    slim = _slim(calls)
    for p in picked:  # show each specialist's tool calls in the trace
        mine = [c for c in slim if c["tool"] in AGENTS[p]["tools"]]
        trace.append(
            {
                "step": AGENTS[p]["name"],
                "detail": f"{len(mine)} tool call(s)",
                "calls": mine,
                "ms": int((time.time() - t1) * 1000),
            }
        )
    trace.append(
        {
            "step": "Answer",
            "detail": "Combined agent wrote the reply from the tool results (lean mode for Groq's token limit).",
        }
    )
    return {
        "answer": text,
        "agents": [AGENTS[p]["name"] for p in picked],
        "trace": trace,
        "sources": tools.sources,
        "mode": llm.last_provider(),
        "ms": int((time.time() - t0) * 1000),
    }


def route(message: str, history_text: str = "") -> tuple[list[str], str]:
    """Supervisor: let the model pick the agents for a message, falling back to keywords."""
    if llm.available():
        try:
            d = llm.generate(
                f"Conversation so far:\n{history_text}\n\nNew user message: {message}\n\n"
                f"Available agents: "
                + json.dumps({k: v["role"] for k, v in AGENTS.items()})
                + '\nPick 1 to 3 agents that are needed. Respond as JSON: {"agents": [...], "reason": "..."}',
                system="You are the supervisor of a clean-air assistant. Route the request to the right specialist "
                "agents.",
                json_mode=True,
                temperature=0,
            )
            if isinstance(d, list):
                d = {"agents": d}
            picked = [a for a in d.get("agents", []) if a in AGENTS][:2]
            if picked:
                return picked, str(d.get("reason", ""))
        except Exception:  # any routing problem -> keyword routing
            pass
    text = message.lower()
    scores = {k: len(re.findall(p, text)) for k, p in KEYWORDS.items()}
    picked = [k for k, s in sorted(scores.items(), key=lambda x: -x[1]) if s > 0][:2] or ["air_analyst"]
    return picked, "Keyword routing (offline mode)"


def _run_specialist(key: str, message: str, ctx: str, tools: Toolbox, lang: str) -> dict:
    spec = AGENTS[key]
    t0 = time.time()
    system = (
        f"You are the {spec['name']} agent in BreatheSmart AI. {spec['role']}\n"
        "Always call tools to get facts; never invent numbers. Use search_knowledge for health or policy facts. "
        "Return concise findings (bullet points) with the exact numbers from tools and passage ids like [S1] "
        "for facts from search_knowledge. Do not write the final answer to the user.\n"
        f"Context: {ctx}"
    )
    decls = []
    for n in spec["tools"]:
        d = {"name": n, "description": TOOL_DECLS[n]["description"]}
        if TOOL_DECLS[n]["parameters"].get("properties"):
            d["parameters"] = TOOL_DECLS[n]["parameters"]
        decls.append(d)
    text, calls = llm.run_tools(system, [{"role": "user", "parts": [{"text": message}]}], decls, tools, max_steps=3)
    return {
        "agent": spec["name"],
        "key": key,
        "findings": text,
        "calls": _slim(calls),
        "ms": int((time.time() - t0) * 1000),
    }


def _slim(calls: list[dict]) -> list[dict]:
    out = []
    for c in calls:
        s = json.dumps(c["result"], default=str)
        out.append({"tool": c["name"], "args": c["args"], "result_preview": s[:400] + ("…" if len(s) > 400 else "")})
    return out


def chat(
    message: str,
    history: list[dict] | None = None,
    lang: str = "en",
    lat: float | None = None,
    lon: float | None = None,
) -> dict:
    """Answer a message with the specialist agents; returns the answer, agents, trace and sources."""
    loc = db.location()
    lat, lon = lat or loc["lat"], lon or loc["lon"]
    history = history or []
    hist_text = "\n".join(f"{h['role']}: {h['content'][:300]}" for h in history[-8:])
    tools = Toolbox(lat, lon)
    ctx = _context(lat, lon)
    t0 = time.time()
    lean = llm.provider_name() == "Groq"  # free tier allows ~8K tokens/min: one agent loop, no extra calls
    picked, reason = route_keywords(message) if lean else route(message, hist_text)
    trace = [{"step": "Supervisor", "detail": f"Routed to {', '.join(AGENTS[p]['name'] for p in picked)}. {reason}"}]
    notice = None
    if llm.available() and lean:
        try:
            return _lean_chat(message, hist_text, picked, ctx, tools, lang, trace, t0)
        except Exception as e:
            notice = str(e) if isinstance(e, llm.LLMUnavailable) else f"Unexpected AI error: {e}"
            trace.append({"step": "Fallback", "detail": f"{notice[:300]} Switched to offline reasoning."})
    elif llm.available():
        try:
            q = f"{hist_text}\nuser: {message}" if hist_text else message

            def safe(k: str) -> dict:
                try:
                    return _run_specialist(k, q, ctx, tools, lang)
                except llm.LLMUnavailable:
                    raise
                except Exception as e:  # one agent failing should not sink the answer
                    return {
                        "agent": AGENTS[k]["name"],
                        "key": k,
                        "findings": f"(agent error: {e})",
                        "calls": [],
                        "ms": 0,
                    }

            with ThreadPoolExecutor(max_workers=2) as ex:
                results = list(ex.map(safe, picked))
            for r in results:
                trace.append({"step": r["agent"], "detail": r["findings"], "calls": r["calls"], "ms": r["ms"]})
            src_list = "\n".join(f"[{s['id']}] {s['doc']} — {s['section']} ({s['source']})" for s in tools.sources)
            final = llm.generate(
                f"User question: {message}\n\nConversation so far:\n{hist_text}\n\nFindings from specialist agents:\n"
                + "\n\n".join(f"## {r['agent']}\n{r['findings']}" for r in results)
                + f"\n\nSources:\n{src_list or 'none'}",
                system=(
                    "You are BreatheSmart AI, a caring clean-air assistant for families in Indian cities. Write the "
                    "final reply.\n"
                    f"- Reply in {llm.LANG_NAMES.get(lang, 'English')}.\n"
                    "- Lead with the direct answer. Then short, specific actions with times.\n"
                    "- Use only numbers present in the findings. Cite knowledge facts as [S1], [S2].\n"
                    "- When a choice has an environmental or exposure effect, add a line starting 'Impact:' with the "
                    "computed numbers.\n"
                    "- Use simple markdown (bold, bullets). Keep it under 220 words. No disclaimers beyond one line if "
                    "health is involved."
                ),
                temperature=0.4,
            )
            if not final:
                raise llm.LLMUnavailable("Gemini returned an empty answer")
            trace.append({"step": "Synthesiser", "detail": "Combined agent findings into the final answer."})
            return {
                "answer": final,
                "agents": [AGENTS[p]["name"] for p in picked],
                "trace": trace,
                "sources": tools.sources,
                "mode": llm.last_provider(),
                "ms": int((time.time() - t0) * 1000),
            }
        except Exception as e:
            notice = str(e) if isinstance(e, llm.LLMUnavailable) else f"Unexpected AI error: {e}"
            trace.append({"step": "Fallback", "detail": f"{notice[:300]} Switched to offline reasoning."})
    else:
        try:
            llm.generate("ping")  # surfaces the real reason (no key vs. key rejected)
        except llm.LLMUnavailable as e:
            notice = str(e)
    try:
        answer = offline_answer(message, picked, tools, trace)
    except Exception as e:
        answer = f"Sorry, I could not build an answer ({e}). Check the backend window for details."
    return {
        "answer": answer,
        "agents": [AGENTS[p]["name"] for p in picked],
        "trace": trace,
        "sources": tools.sources,
        "mode": "offline",
        "notice": notice,
        "ms": int((time.time() - t0) * 1000),
    }


# ------------------------------------------------------------------ offline reasoning
def offline_answer(message: str, picked: list[str], tools: Toolbox, trace: list[dict]) -> str:
    """Rule-based answer from the same tools when the AI is unavailable."""
    lines = []
    aq = tools.get_air_quality()
    trace.append(
        {
            "step": "Air Analyst",
            "detail": f"AQI {aq['aqi']} ({aq['band']})",
            "calls": [{"tool": "get_air_quality", "args": {}, "result_preview": json.dumps(aq)[:300]}],
        }
    )
    if re.search(r"weather|rain|temperature|hot|cold|fog|wind|humid|sunny|cloud|umbrella", message, re.I):
        w = tools.get_weather()
        n, t = w["now"], w["today"]
        trace.append(
            {
                "step": "Air Analyst",
                "detail": "Read live weather",
                "calls": [{"tool": "get_weather", "args": {}, "result_preview": json.dumps(w, default=str)[:300]}],
            }
        )
        lines.append(
            f"**Weather now:** {str(n.get('sky') or '').lower()}, {n.get('temp_c')}°C "
            f"(feels {n.get('feels_like_c')}°C), "
            f"humidity {n.get('humidity_pct')}%, wind {n.get('wind_kmh')} km/h. Today {t.get('min')}–{t.get('max')}°C, "
            f"{t.get('rain_pct')}% chance of rain."
        )
    lines.append(f"**Air now: AQI {aq['aqi']} ({aq['band']}).** Main pollutant {aq['dominant']}. {aq['health']}")
    win = tools.find_clean_windows(2, 6, 21)
    if win["best"]:
        b = win["best"][0]
        lines.append(
            f"- Cleanest 2-hour window: **{b['start'][11:16]}–{int(b['end'][11:13]) + 1:02d}:00** "
            f"(AQI about {b['avg_aqi']}, {b['band']})."
        )
    if win["worst"]:
        w = win["worst"][0]
        lines.append(f"- Avoid outdoors around **{w['start'][11:16]}** (AQI about {w['avg_aqi']}).")
    if "health_guardian" in picked or "routine_planner" in picked:
        fam = tools.get_family()["members"]
        named = [m for m in fam if m["name"].lower() in message.lower() or m["relation"] in message.lower()] or fam
        for m in named[:4]:
            r = tools.assess_member(m["name"])
            lines.append(
                f"- **{r['name']}** ({r['mode_label']}): risk {r['level']} ({r['score']}/100). "
                f"Outdoors {'OK in clean windows' if r['outdoor_ok'] else 'not advised now'}; mask: {r['mask']}."
            )
        trace.append(
            {"step": "Health Guardian", "detail": f"Assessed {len(named[:4])} member(s) with the risk scorer."}
        )
    if "indoor_advisor" in picked:
        st = tools.indoor_status()
        bh = st["best_ventilation_hour"]
        lines.append(
            f"- Indoor: ventilate around **{bh['time'][11:16]}** (outdoor PM2.5 ~{bh['outdoor_pm25']}); "
            "otherwise keep windows closed and run the purifier."
        )
        trace.append({"step": "Indoor Advisor", "detail": "Built the window plan from forecast vs indoor sensors."})
    if "impact_explainer" in picked or "route_agent" in picked:
        km = float((re.search(r"(\d+(\.\d+)?)\s*km", message) or [None, 10])[1])
        t = tools.trip_impact(km, "metro")
        lines.append(
            f"- Impact: taking the metro instead of a petrol car for {km:g} km saves **{t['co2_saved_kg']} kg CO₂** "
            f"and about ₹{t['money_saved_inr']} in fuel per trip."
        )
        trace.append({"step": "Impact Explainer", "detail": "Calculated trip impact with emission factors."})
    if "community_coordinator" in picked:
        reps = tools.community_reports()["reports"]
        lines.append(
            f"- Community: {len(reps)} recent reports nearby; most common: "
            f"{max({r['kind'] for r in reps}, key=[r['kind'] for r in reps].count).replace('_', ' ')}."
        )
    kb = tools.search_knowledge(message)["passages"]
    if kb:
        p = kb[0]
        first = re.split(r"(?<=\.)\s", p["text"])[:2]
        lines.append(f"\n{' '.join(first)} [{p['id']}]")
        trace.append({"step": "Knowledge", "detail": f"Retrieved {len(kb)} passages (BM25)."})
    lines.append("\n_Offline mode: add a Groq API key in backend/.env for full conversational answers._")
    return "\n".join(lines)
