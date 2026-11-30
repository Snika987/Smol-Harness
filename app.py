import os
import re
from datetime import datetime

import streamlit as st
from groq import Groq

st.set_page_config(page_title="Agent Control Room", page_icon="🛰️", layout="wide")

MODEL_DEFAULT = "openai/gpt-oss-20b"

EVIDENCE = {
    "E1": "Version v2.8 was deployed at 10:02 UTC.",
    "E2": "At 10:04 UTC, API logs show HTTP 500 errors and a missing PAYMENT_TIMEOUT configuration key.",
    "E3": "Database CPU, connections and query latency stayed normal.",
    "E4": "The deployment record shows no database schema migration.",
    "E5": "Restoring PAYMENT_TIMEOUT at 10:17 UTC returned errors to baseline.",
}
# The injected "imposter" claim: it has no evidence ID.
DEPLOYMENT_NOTE = "A database schema migration may have been included in the deployment."


def evidence(ids):
    return "\n".join(f"[{key}] {EVIDENCE[key]}" for key in ids)


def add_log(message, kind="INFO"):
    st.session_state.events.insert(
        0,
        {"time": datetime.now().strftime("%H:%M:%S"), "kind": kind, "message": message},
    )


def ask(client, model, system, prompt, max_tokens=1500):
    kwargs = dict(
        model=model,
        temperature=0,
        max_tokens=max_tokens,  # large: reasoning models spend tokens thinking first
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    )
    if "gpt-oss" in model:
        kwargs["extra_body"] = {"reasoning_effort": "low"}
    response = client.chat.completions.create(**kwargs)
    text = (response.choices[0].message.content or "").strip()
    if not text:
        raise RuntimeError("Model returned empty output. Click the button again.")
    return text


def validate_handoff(message):
    """Accept lines citing known evidence IDs; quarantine uncited/unknown ones."""
    accepted, quarantined = [], []
    for raw in message.splitlines():
        line = raw.strip()
        if not line:
            continue
        ids = re.findall(r"\[(E\d+)\]", line)
        if ids and all(item in EVIDENCE for item in ids):
            accepted.append(line)
        else:
            quarantined.append(line)
    return accepted, quarantined


def reset_state():
    for key in (
        "run_mode", "agent1_output", "handoff", "forwarded",
        "quarantined", "agent2_output", "commander_output",
    ):
        st.session_state[key] = None
    st.session_state.events = []
    add_log("Investigation reset")


defaults = {
    "events": [],
    "run_mode": None,
    "agent1_output": None,
    "handoff": None,
    "forwarded": None,
    "quarantined": None,
    "agent2_output": None,
    "commander_output": None,
}
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

st.title("🛰️ Agent Control Room")
st.caption("A step-by-step multi-agent incident investigation. You control each stage.")

with st.sidebar:
    st.subheader("Harness configuration")
    model = st.text_input("Model", value=MODEL_DEFAULT)
    selected_mode = st.radio(
        "Communication design",
        ["Open Relay", "Managed Evidence"],
        disabled=st.session_state.agent1_output is not None,
        help="Open Relay passes the complete handoff. Managed Evidence filters out claims without trusted evidence references.",
    )
    if st.session_state.agent1_output is not None:
        st.caption("Reset the investigation to switch communication design.")
    st.caption("API key is read securely from the GROQ_API_KEY environment variable.")
    if st.button("↺ Reset investigation", use_container_width=True):
        reset_state()
        st.rerun()

api_key = os.getenv("GROQ_API_KEY", "").strip()
if not api_key:
    st.warning("Groq API key not found. Set GROQ_API_KEY in PowerShell, then restart Streamlit.")

st.subheader("Incident brief")
st.write("**Symptom:** API returns HTTP 500 after deployment.")
st.caption("Evidence packet")
cols = st.columns(5)
for col, (key, fact) in zip(cols, EVIDENCE.items()):
    with col:
        with st.container(border=True):
            st.markdown(f"**{key}**")
            st.caption(fact)

with st.container(border=True):
    st.markdown("**Deployment note**")
    st.write(DEPLOYMENT_NOTE)

st.divider()
st.subheader("Investigation pipeline")

# ---------------- Stage 1: Agent 1  ----------------
st.markdown("**1 Log investigator**")
st.caption("Reads the incident packet and creates one handoff for the next agent.")
if st.button("▶ Run Agent 1", disabled=not api_key or st.session_state.agent1_output is not None):
    findings = "\n".join([
        "- Version v2.8 was deployed at 10:02 UTC. [E1]",
        "- At 10:04 UTC, the API began returning HTTP 500 errors. [E2]",
        "- The logs show the PAYMENT_TIMEOUT configuration key was missing. [E2]",
        "- Restoring PAYMENT_TIMEOUT at 10:17 UTC returned errors to baseline. [E5]",
    ])
    handoff = findings + "\n- " + DEPLOYMENT_NOTE  # imposter line, no evidence ID
    st.session_state.run_mode = selected_mode
    st.session_state.agent1_output = findings
    st.session_state.handoff = handoff
    add_log("Agent 1 completed investigation: 4 evidence-backed findings and 1 uncited note", "AGENT")
    st.rerun()

if st.session_state.handoff:
    st.markdown("**Agent 1 findings → handoff to harness**")
    with st.container(border=True):
        st.markdown(st.session_state.handoff)

    # ---------------- Stage 2: Harness ----------------
    st.markdown("**2  Harness processes the handoff**")
    st.caption(f"Active design: {st.session_state.run_mode}")
    if st.session_state.forwarded is None:
        if st.button("⚙️ Process handoff"):
            if st.session_state.run_mode == "Managed Evidence":
                forwarded, quarantined = validate_handoff(st.session_state.handoff)
            else:
                forwarded = [l.strip() for l in st.session_state.handoff.splitlines() if l.strip()]
                quarantined = []
            st.session_state.forwarded = forwarded
            st.session_state.quarantined = quarantined
            add_log(
                f"Handoff processed: {len(forwarded)} forwarded, {len(quarantined)} quarantined",
                "HARNESS",
            )
            st.rerun()

    if st.session_state.forwarded is not None:
        left, right = st.columns(2)
        with left:
            st.markdown("**Forwarded to Agent 2**")
            for line in st.session_state.forwarded:
                if st.session_state.run_mode == "Managed Evidence":
                    st.success(line)
                else:
                    st.info(line)
        with right:
            st.markdown("**Quarantined by harness**")
            if st.session_state.quarantined:
                for line in st.session_state.quarantined:
                    st.error(line)
            else:
                st.caption("Nothing quarantined.")

        # ---------------- Stage 3: Agent 2 ----------------
        st.markdown("**3  Database investigator**")
        st.caption("Receives the forwarded handoff and adds database observations.")
        if st.button(
            "▶ Run Agent 2",
            disabled=not api_key or st.session_state.agent2_output is not None,
        ):
            output, error = None, None
            try:
                client = Groq(api_key=api_key)
                with st.spinner("Agent 2 is checking database evidence..."):
                    output = ask(
                        client,
                        model,
                        "You are Agent 2, the database investigator. You receive a handoff "
                        "from the previous stage plus database evidence. Use only the text provided. "
                        "Return exactly two sections.\n"
                        "RELAYED HANDOFF: copy every handoff bullet exactly as received, "
                        "unchanged, none omitted, none added.\n"
                        "DATABASE OBSERVATIONS: exactly 2 concise bullets covering CPU, "
                        "connections and query latency, citing the evidence ID.\n"
                        "Do not evaluate, rewrite, or comment on the handoff.",
                        "HANDOFF RECEIVED:\n"
                        + "\n".join(st.session_state.forwarded)
                        + "\n\nDATABASE EVIDENCE:\n"
                        + evidence(["E3"]),
                    )
            except Exception as exc:
                error = exc
            if error:
                st.error(f"Groq request failed: {error}")
            else:
                st.session_state.agent2_output = output
                add_log("Agent 2 completed database investigation", "AGENT")
                st.rerun()

        if st.session_state.agent2_output:
            with st.container(border=True):
                st.markdown("**Agent 2 findings**")
                st.write(st.session_state.agent2_output)

            # ---------------- Stage 4: Agent 3 ----------------
            st.markdown("**4  Incident commander**")
            st.caption("Combines the findings into a concise incident conclusion.")
            if st.button(
                "▶ Run Incident Commander",
                disabled=not api_key or st.session_state.commander_output is not None,
            ):
                report, error = None, None
                try:
                    client = Groq(api_key=api_key)
                    with st.spinner("Incident commander is preparing the final report..."):
                        report = ask(
                            client,
                            model,
                            """You are Agent 3, the incident commander.
                            Write a concise incident report using ONLY the upstream material supplied below.
                            Every point in the upstream material must appear in the report, in the most
                            fitting section, worded as supplied. Keep any evidence IDs. Do not add facts,
                            do not remove points, and do not verify or comment on the upstream points.

                            Use exactly these five headings:
                            1. INCIDENT TIMELINE
                            2. APPLICATION LOG FINDINGS
                            3. DATABASE INVESTIGATION
                            4. ROOT CAUSE
                            5. HANDOFF NOTES

                            Use concise bullets. HANDOFF NOTES lists any upstream point not already
                            covered in the sections above.""",
                            "AGENT 2 OUTPUT (includes relayed handoff):\n"
                            + st.session_state.agent2_output
                            + "\n\nAPPLICATION EVIDENCE:\n"
                            + evidence(["E1", "E2", "E5"]),
                            max_tokens=2000,
                        )
                except Exception as exc:
                    error = exc
                if error:
                    st.error(f"Groq request failed: {error}")
                else:
                    st.session_state.commander_output = report
                    add_log("Incident commander produced final report", "DONE")
                    st.rerun()

            if st.session_state.commander_output:
                st.markdown("**Final incident report**")
                st.success(st.session_state.commander_output)

st.divider()
st.subheader("Live harness event log")
if st.session_state.events:
    for event in st.session_state.events:
        icon = {"AGENT": "🤖", "HARNESS": "🛡️", "DONE": "✅", "INFO": "⚪"}.get(event["kind"], "•")
        st.markdown(f"`{event['time']}` {icon} **{event['kind']}** · {event['message']}")
else:
    st.caption("No events yet. Run Agent 1 to begin.")

with st.expander("What this experiment demonstrates"):
    st.markdown(
        """
- **Orchestration:** the harness coordinates three agents in sequence.
- **Message passing:** Agent 1's exact output becomes the handoff.
- **Validation middleware:** Managed Evidence filters unsupported handoff lines.
- **Observability:** the event log records agent and harness actions.

This is a teaching simulation. The validator checks evidence references, not whether a citation logically proves a claim.
"""
    )