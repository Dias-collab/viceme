from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[3]


def load_json(path: str, fallback: Any) -> Any:
    file_path = PROJECT_ROOT / path
    if not file_path.exists():
        return fallback
    return json.loads(file_path.read_text(encoding="utf-8"))


def apply_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
            --vm-ink: #15202b;
            --vm-muted: #637083;
            --vm-border: #dbe2ea;
            --vm-panel: #ffffff;
            --vm-soft: #f5f7fb;
            --vm-blue: #2563eb;
            --vm-teal: #0f9f8f;
            --vm-amber: #c77803;
            --vm-coral: #e05d5d;
            --vm-mint: #35b779;
            --vm-lavender: #7c5cff;
            --vm-red: #d14343;
        }

        .stApp {
            background:
                linear-gradient(145deg, rgba(255, 248, 235, 0.78) 0%, rgba(239, 249, 247, 0.82) 42%, rgba(244, 247, 255, 0.88) 100%);
            color: var(--vm-ink);
        }

        [data-testid="stHeader"] {
            background: transparent !important;
            border-bottom: none !important;
            box-shadow: none !important;
        }

        [data-testid="stToolbar"] {
            display: none !important;
        }

        [data-testid="stDecoration"] {
            display: none !important;
        }

        [data-testid="stSidebar"] {
            background:
                linear-gradient(180deg, #14202b 0%, #1c2d3a 56%, #223746 100%);
            border-right: 0;
            box-shadow: 16px 0 44px rgba(21, 32, 43, 0.16);
        }

        [data-testid="stSidebar"] * {
            color: rgba(255, 255, 255, 0.9);
        }

        [data-testid="stSidebarNav"] {
            display: none;
        }

        [data-testid="stSidebarNav"] a {
            border-radius: 8px;
            margin: 0.15rem 0.25rem;
        }

        [data-testid="stSidebarNav"] a:hover {
            background: rgba(37, 99, 235, 0.08);
        }

        .block-container {
            padding-top: 2.2rem;
            padding-bottom: 3rem;
            max-width: 1180px;
        }

        h1, h2, h3 {
            letter-spacing: 0;
            color: var(--vm-ink);
        }

        h1 {
            font-size: 2.2rem;
            line-height: 1.1;
            margin-bottom: 0.35rem;
        }

        .vm-kicker {
            color: var(--vm-blue);
            font-size: 0.78rem;
            font-weight: 800;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            margin-bottom: 0.4rem;
        }

        .vm-subtitle {
            color: var(--vm-muted);
            font-size: 1.02rem;
            line-height: 1.55;
            max-width: 780px;
            margin-bottom: 1.35rem;
        }

        .vm-hero {
            background:
                linear-gradient(135deg, rgba(255,255,255,0.76) 0%, rgba(246,252,250,0.72) 100%);
            border: 0;
            border-radius: 18px;
            padding: 1.6rem;
            box-shadow: 0 22px 70px rgba(21, 32, 43, 0.10);
            margin-bottom: 1.1rem;
            backdrop-filter: blur(14px);
        }

        .vm-hero-title {
            font-size: 1.55rem;
            font-weight: 850;
            line-height: 1.2;
            color: var(--vm-ink);
            max-width: 820px;
        }

        .vm-hero-copy {
            color: var(--vm-muted);
            font-size: 0.98rem;
            line-height: 1.55;
            max-width: 820px;
            margin-top: 0.5rem;
        }

        .vm-home-eyebrow {
            color: var(--vm-teal);
            font-size: 0.8rem;
            font-weight: 850;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            margin-bottom: 0.55rem;
        }

        .vm-home-title {
            color: var(--vm-ink);
            font-size: clamp(2.1rem, 5vw, 4rem);
            line-height: 0.98;
            font-weight: 900;
            max-width: 980px;
            margin: 0 0 0.95rem;
        }

        .vm-home-subtitle {
            color: #435267;
            font-size: 1.12rem;
            line-height: 1.6;
            max-width: 760px;
        }

        .vm-home-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 0.7rem;
            margin-top: 1.2rem;
        }

        .vm-action-pill {
            border-radius: 999px;
            padding: 0.58rem 0.9rem;
            background: rgba(255, 255, 255, 0.82);
            color: #2f3d4d;
            font-weight: 760;
            box-shadow: 0 10px 30px rgba(21, 32, 43, 0.08);
        }

        .vm-action-pill-primary {
            background: #15202b;
            color: #ffffff;
        }

        .vm-card {
            background: rgba(255, 255, 255, 0.88);
            border: 0;
            border-radius: 8px;
            padding: 1.05rem 1.1rem;
            box-shadow: 0 12px 30px rgba(21, 32, 43, 0.06);
            height: 100%;
        }

        .vm-card-title {
            color: var(--vm-muted);
            font-size: 0.78rem;
            font-weight: 750;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            margin-bottom: 0.3rem;
        }

        .vm-card-value {
            color: var(--vm-ink);
            font-size: 1.65rem;
            font-weight: 800;
            line-height: 1.1;
        }

        .vm-card-note {
            color: var(--vm-muted);
            font-size: 0.9rem;
            margin-top: 0.45rem;
        }

        .vm-today-hero {
            display: grid;
            grid-template-columns: minmax(0, 1.45fr) minmax(280px, 0.75fr);
            gap: 1rem;
            align-items: stretch;
            background: rgba(255, 255, 255, 0.84);
            border-radius: 12px;
            padding: 1.35rem;
            box-shadow: 0 18px 54px rgba(21, 32, 43, 0.10);
            margin-bottom: 1rem;
        }

        .vm-today-title {
            font-size: clamp(2rem, 4vw, 3.1rem);
            line-height: 1;
            font-weight: 900;
            margin: 0 0 0.65rem;
        }

        .vm-next-action-card {
            background: #15202b;
            color: #ffffff;
            border-radius: 8px;
            padding: 1rem;
            min-height: 140px;
            display: flex;
            flex-direction: column;
            justify-content: center;
        }

        .vm-next-action-card .vm-card-title,
        .vm-next-action-card .vm-card-value,
        .vm-next-action-card .vm-card-note {
            color: #ffffff !important;
        }

        .vm-today-panel {
            min-height: 220px;
        }

        .vm-today-list {
            margin: 0.45rem 0 0;
            padding-left: 1.1rem;
            color: var(--vm-ink);
        }

        .vm-today-list li {
            margin: 0.42rem 0;
            line-height: 1.35;
        }

        .vm-pill-row {
            display: flex;
            flex-wrap: wrap;
            gap: 0.45rem;
            margin-top: 0.7rem;
        }

        .vm-pill {
            display: inline-flex;
            align-items: center;
            border: 1px solid #cfd9e5;
            border-radius: 999px;
            color: #2f3d4d;
            background: #ffffff;
            font-size: 0.82rem;
            font-weight: 650;
            padding: 0.28rem 0.62rem;
        }

        .vm-timeline {
            display: grid;
            gap: 0.6rem;
            margin-top: 0.6rem;
        }

        .vm-event {
            display: grid;
            grid-template-columns: minmax(6.2rem, 7.5rem) 1fr;
            gap: 0.85rem;
            align-items: center;
            background: #ffffff;
            border: 1px solid var(--vm-border);
            border-left: 4px solid var(--vm-teal);
            border-radius: 8px;
            padding: 0.72rem 0.85rem;
        }

        .vm-event-time {
            color: var(--vm-muted);
            font-size: 0.82rem;
            font-weight: 750;
        }

        .vm-event-title {
            color: var(--vm-ink);
            font-weight: 760;
        }

        .vm-event-work {
            border-left-color: var(--vm-blue);
        }

        .vm-event-commute {
            border-left-color: var(--vm-amber);
        }

        .vm-event-meal {
            border-left-color: #7c5cff;
        }

        .vm-event-rest,
        .vm-event-sleep {
            border-left-color: var(--vm-teal);
        }

        .vm-event-free {
            border-left-color: #2f9e44;
            background: #f5fff7;
        }

        .vm-plan-step {
            background: #ffffff;
            border: 1px solid var(--vm-border);
            border-radius: 8px;
            padding: 0.85rem 0.95rem;
            margin-bottom: 0.6rem;
        }

        .vm-plan-step strong {
            color: var(--vm-blue);
        }

        .vm-section-label {
            color: var(--vm-muted);
            font-size: 0.76rem;
            font-weight: 800;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            margin: 1.05rem 0 0.35rem;
        }

        .vm-proof-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.9rem;
            margin: 1rem 0 1.25rem;
        }

        .vm-proof {
            background: rgba(255, 255, 255, 0.68);
            border: 0;
            border-radius: 18px;
            padding: 1.05rem;
            box-shadow: 0 16px 44px rgba(21, 32, 43, 0.07);
            backdrop-filter: blur(12px);
        }

        .vm-proof strong {
            color: var(--vm-ink);
            display: block;
            font-size: 1.02rem;
            margin-bottom: 0.25rem;
        }

        .vm-proof span {
            color: var(--vm-muted);
            font-size: 0.86rem;
            line-height: 1.45;
        }

        .vm-soft-panel {
            background: rgba(255, 255, 255, 0.62);
            border-radius: 20px;
            padding: 1.05rem;
            box-shadow: 0 18px 54px rgba(21, 32, 43, 0.07);
            backdrop-filter: blur(14px);
        }

        .vm-roadmap {
            display: grid;
            gap: 0.55rem;
        }

        .vm-roadmap-step {
            display: grid;
            grid-template-columns: 2.4rem 1fr;
            gap: 0.75rem;
            align-items: start;
            background: rgba(255, 255, 255, 0.66);
            border-radius: 16px;
            padding: 0.75rem;
            opacity: 0.58;
            transition: 160ms ease;
        }

        .vm-roadmap-step-active {
            opacity: 1;
            background: rgba(255, 255, 255, 0.94);
            box-shadow: 0 14px 34px rgba(37, 99, 235, 0.13);
            outline: 1px solid rgba(37, 99, 235, 0.28);
        }

        .vm-roadmap-index {
            width: 2.35rem;
            height: 2.35rem;
            display: grid;
            place-items: center;
            border-radius: 999px;
            background: #15202b;
            color: #ffffff;
            font-weight: 850;
        }

        .vm-roadmap-step strong {
            display: block;
            color: var(--vm-ink);
            font-size: 0.98rem;
            margin-bottom: 0.16rem;
        }

        .vm-roadmap-step span {
            color: var(--vm-muted);
            font-size: 0.86rem;
            line-height: 1.42;
        }

        .vm-energy-card {
            background: linear-gradient(135deg, rgba(255,255,255,0.74), rgba(255,248,235,0.78));
            border-radius: 20px;
            padding: 1.1rem;
            box-shadow: 0 18px 54px rgba(21, 32, 43, 0.08);
            backdrop-filter: blur(14px);
        }

        .vm-battery {
            height: 0.86rem;
            border-radius: 999px;
            background: rgba(21, 32, 43, 0.1);
            overflow: hidden;
            margin: 0.75rem 0 0.45rem;
        }

        .vm-battery-fill {
            height: 100%;
            border-radius: 999px;
            background: linear-gradient(90deg, var(--vm-coral), var(--vm-amber), var(--vm-mint));
            animation: vmFill 900ms ease-out both;
        }

        @keyframes vmFill {
            from { width: 0; }
        }

        .vm-mini-bars {
            display: grid;
            grid-template-columns: repeat(12, 1fr);
            gap: 0.28rem;
            align-items: end;
            height: 3.6rem;
            margin-top: 0.65rem;
        }

        .vm-mini-bar {
            border-radius: 999px 999px 4px 4px;
            background: linear-gradient(180deg, var(--vm-teal), #b7efe5);
            min-height: 0.6rem;
        }

        .vm-mini-bar-busy {
            background: linear-gradient(180deg, var(--vm-coral), #ffd4d4);
        }

        .vm-dashboard-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.9rem;
            margin: 1rem 0;
        }

        .vm-insight-card {
            background: rgba(255, 255, 255, 0.76);
            border-radius: 20px;
            padding: 1.05rem;
            box-shadow: 0 18px 54px rgba(21, 32, 43, 0.07);
            backdrop-filter: blur(14px);
        }

        .vm-insight-number {
            color: var(--vm-ink);
            font-size: 2.05rem;
            font-weight: 900;
            line-height: 1;
            margin: 0.35rem 0 0.3rem;
        }

        .vm-recommendation {
            background:
                linear-gradient(135deg, rgba(21, 32, 43, 0.94), rgba(31, 49, 64, 0.92));
            border-radius: 20px;
            padding: 1.2rem;
            color: #ffffff;
            box-shadow: 0 24px 70px rgba(21, 32, 43, 0.22);
        }

        .vm-recommendation * {
            color: #ffffff;
        }

        .vm-data-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.8rem;
            padding: 0.55rem 0;
            border-bottom: 1px solid rgba(99, 112, 131, 0.14);
        }

        .vm-data-row:last-child {
            border-bottom: 0;
        }

        .vm-check {
            border-radius: 999px;
            background: #dff8eb;
            color: #1c6b31 !important;
            font-weight: 850;
            padding: 0.18rem 0.52rem;
            font-size: 0.78rem;
        }

        .vm-sidebar-brand {
            font-size: 1.3rem;
            font-weight: 900;
            letter-spacing: 0;
            margin: 0.2rem 0 0.1rem;
        }

        .vm-sidebar-subtitle {
            color: rgba(255, 255, 255, 0.62) !important;
            font-size: 0.82rem;
            line-height: 1.35;
            margin-bottom: 0.8rem;
        }

        .vm-sidebar-section {
            color: rgba(255, 255, 255, 0.52) !important;
            font-size: 0.72rem;
            font-weight: 850;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            margin: 1rem 0 0.25rem;
        }

        [data-testid="stSidebar"] [data-testid="stPageLink"] a {
            background: rgba(255, 255, 255, 0.06);
            border-radius: 10px;
            min-height: 2.35rem;
        }

        [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover {
            background: rgba(255, 255, 255, 0.12);
        }

        .vm-status-strip {
            display: flex;
            flex-wrap: wrap;
            gap: 0.55rem;
            margin: 0.75rem 0 1.05rem;
        }

        .vm-status {
            background: #ffffff;
            border: 1px solid var(--vm-border);
            border-radius: 8px;
            color: #2f3d4d;
            font-size: 0.84rem;
            font-weight: 700;
            padding: 0.45rem 0.65rem;
        }

        .vm-status-good {
            border-color: #b7dfc1;
            background: #f5fff7;
            color: #1c6b31;
        }

        .vm-status-warn {
            border-color: #efd29a;
            background: #fff8eb;
            color: #7a4d06;
        }

        .stButton > button,
        .stFormSubmitButton > button {
            border-radius: 8px;
            border: 1px solid #1f5fd3;
            background: #2563eb;
            color: #ffffff;
            font-weight: 750;
            min-height: 2.65rem;
            box-shadow: 0 10px 24px rgba(37, 99, 235, 0.22);
        }

        .stButton > button:hover,
        .stFormSubmitButton > button:hover {
            border-color: #1749a6;
            background: #1d4ed8;
            color: #ffffff;
        }

        [data-testid="stRadio"] [role="radiogroup"] {
            gap: 0.35rem;
        }

        [data-testid="stRadio"] [role="radio"] {
            background: rgba(255, 255, 255, 0.86) !important;
            border: 1px solid #cfd9e5 !important;
            border-radius: 8px !important;
            padding: 0.42rem 0.62rem !important;
            color: #2f3d4d !important;
        }

        [data-testid="stRadio"] [role="radio"][aria-checked="true"] {
            background: #2563eb !important;
            border-color: #2563eb !important;
            color: #ffffff !important;
        }

        [data-testid="stRadio"] [role="radio"] * {
            color: inherit !important;
        }

        .stButton > button:disabled,
        .stFormSubmitButton > button:disabled {
            background: #e7edf5 !important;
            border-color: #c7d2e2 !important;
            color: #5f6d7f !important;
            box-shadow: none !important;
            opacity: 1 !important;
        }

        [data-testid="stTabs"] button,
        [data-baseweb="tab"] {
            background: #ffffff !important;
            color: #263445 !important;
            border: 1px solid #cfd9e5 !important;
            border-radius: 8px !important;
            margin-right: 0.35rem !important;
            font-weight: 750 !important;
        }

        [data-testid="stTabs"] button[aria-selected="true"],
        [data-baseweb="tab"][aria-selected="true"] {
            background: #15202b !important;
            color: #ffffff !important;
            border-color: #15202b !important;
        }

        [data-testid="stTabs"] button *,
        [data-baseweb="tab"] * {
            color: inherit !important;
        }

        button[data-testid="stBaseButton-segmented_control"],
        button[kind="segmented_control"] {
            background: #ffffff !important;
            border: 1px solid #cfd9e5 !important;
            color: #2f3d4d !important;
            box-shadow: none !important;
        }

        button[data-testid="stBaseButton-segmented_control"] *,
        button[kind="segmented_control"] * {
            color: #2f3d4d !important;
        }

        button[data-testid="stBaseButton-segmented_controlActive"],
        button[kind="segmented_controlActive"] {
            background: #2563eb !important;
            border: 1px solid #2563eb !important;
            color: #ffffff !important;
            box-shadow: 0 10px 22px rgba(37, 99, 235, 0.2) !important;
        }

        button[data-testid="stBaseButton-segmented_controlActive"] *,
        button[kind="segmented_controlActive"] * {
            color: #ffffff !important;
        }

        header button,
        [data-testid="stToolbar"] button {
            background: rgba(255, 255, 255, 0.92) !important;
            color: #15202b !important;
            border-color: #cfd9e5 !important;
        }

        header button *,
        [data-testid="stToolbar"] button * {
            color: #15202b !important;
        }

        [data-testid="stTextInput"] label,
        [data-testid="stNumberInput"] label,
        [data-testid="stTextArea"] label,
        [data-testid="stDateInput"] label,
        [data-testid="stTimeInput"] label,
        [data-testid="stSelectbox"] label,
        [data-testid="stMultiSelect"] label,
        [data-testid="stSlider"] label {
            color: #2f3d4d !important;
            font-weight: 750;
        }

        [data-testid="stTextInput"] label p,
        [data-testid="stNumberInput"] label p,
        [data-testid="stTextArea"] label p,
        [data-testid="stDateInput"] label p,
        [data-testid="stTimeInput"] label p,
        [data-testid="stSelectbox"] label p,
        [data-testid="stMultiSelect"] label p,
        [data-testid="stSlider"] label p {
            color: #2f3d4d !important;
        }

        [data-baseweb="input"],
        [data-baseweb="textarea"],
        [data-baseweb="select"],
        [data-baseweb="select"] > div {
            background: #ffffff !important;
            border-color: #cfd9e5 !important;
            color: #15202b !important;
        }

        /* Fix: selected value text visible on white background */
        [data-baseweb="select"] div,
        [data-baseweb="select"] span,
        [data-baseweb="select"] input,
        [data-baseweb="select"] [class*="ValueContainer"],
        [data-baseweb="select"] [class*="SingleValue"],
        [data-baseweb="select"] [class*="Placeholder"],
        [data-testid="stSelectbox"] [data-baseweb="select"] *:not(svg):not(path) {
            background: #ffffff !important;
            color: #15202b !important;
        }

        /* Dropdown arrow keep visible */
        [data-baseweb="select"] svg {
            color: #637083 !important;
            fill: #637083 !important;
        }

        [data-baseweb="popover"],
        [data-baseweb="menu"] {
            background: #ffffff !important;
            color: #15202b !important;
        }

        [role="option"],
        [role="listbox"],
        [role="listbox"] * {
            background: #ffffff !important;
            color: #15202b !important;
        }

        [role="option"]:hover,
        [role="option"][aria-selected="true"] {
            background: #f0f4ff !important;
            color: #15202b !important;
        }

        [data-testid="stMarkdownContainer"],
        [data-testid="stMarkdownContainer"] p,
        [data-testid="stMarkdownContainer"] li,
        [data-testid="stMarkdownContainer"] span {
            color: inherit;
        }

        .vm-card,
        .vm-soft-panel,
        .vm-insight-card,
        .vm-recommendation {
            color: #15202b;
        }

        [data-testid="stTextInput"] input,
        [data-testid="stNumberInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stDateInput"] input,
        [data-testid="stTimeInput"] input,
        [data-baseweb="input"] input,
        [data-baseweb="textarea"] textarea {
            background: #ffffff !important;
            color: var(--vm-ink) !important;
            border-radius: 8px;
            border-color: #cfd9e5;
        }

        [data-testid="stTextInput"] input::placeholder,
        [data-testid="stTextArea"] textarea::placeholder {
            color: #7a8796 !important;
            opacity: 1;
        }

        [data-testid="stSlider"] [role="slider"] {
            background: #2563eb !important;
            border-color: #2563eb !important;
        }

        div[data-testid="stMetric"] {
            background: rgba(255, 255, 255, 0.88);
            border: 1px solid var(--vm-border);
            border-radius: 8px;
            padding: 0.9rem 1rem;
            box-shadow: 0 10px 26px rgba(21, 32, 43, 0.05);
        }

        [data-testid="stAlert"] p,
        [data-testid="stAlert"] div {
            color: #2f3d4d !important;
        }

        /* ── Prevent white-on-white in native Streamlit widgets ─────── */
        [data-testid="stMetricLabel"] p,
        [data-testid="stMetricLabel"] div,
        [data-testid="stMetricLabel"] span {
            color: #637083 !important;
        }

        [data-testid="stMetricValue"] div,
        [data-testid="stMetricValue"] span {
            color: #15202b !important;
        }

        [data-testid="stCaptionContainer"] p,
        [data-testid="stCaptionContainer"] span {
            color: #637083 !important;
        }

        [data-testid="stCheckbox"] label p,
        [data-testid="stCheckbox"] span {
            color: #2f3d4d !important;
        }

        [data-testid="stWidgetLabel"] p,
        [data-testid="stWidgetLabel"] label {
            color: #2f3d4d !important;
        }

        /* Expander header text always readable */
        [data-testid="stExpander"] summary p,
        [data-testid="stExpander"] summary span {
            color: #2f3d4d !important;
        }

        /* Page link text readable on light background */
        [data-testid="stPageLink"] a,
        [data-testid="stPageLink"] a p,
        [data-testid="stPageLink"] a span {
            color: #2563eb !important;
        }

        [data-testid="stSidebar"] [data-testid="stPageLink"] a,
        [data-testid="stSidebar"] [data-testid="stPageLink"] a p,
        [data-testid="stSidebar"] [data-testid="stPageLink"] a span {
            color: rgba(255, 255, 255, 0.85) !important;
        }

        /* Select slider track value label */
        [data-testid="stSlider"] [data-testid="stTickBarMin"],
        [data-testid="stSlider"] [data-testid="stTickBarMax"],
        [data-testid="stSlider"] p {
            color: #637083 !important;
        }

        @media (max-width: 760px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }

            .vm-event {
                grid-template-columns: 1fr;
                gap: 0.25rem;
            }

            .vm-proof-grid {
                grid-template-columns: 1fr;
            }

            .vm-dashboard-grid {
                grid-template-columns: 1fr;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    render_app_sidebar()
    _render_agent_badge()


def _render_agent_badge() -> None:
    trace_result = st.session_state.get("latest_agent_trace_result") or {}
    traces = trace_result.get("agent_traces") if isinstance(trace_result, dict) else []
    traces = traces or []
    if not isinstance(traces, list):
        traces = []
    if not traces:
        return

    last = traces[-1] if isinstance(traces[-1], dict) else {}
    agent_name = str(last.get("name", "agent")).replace("_", " ").title()
    output_raw = str(last.get("output", "") or "")
    try:
        import json as _json
        parsed = _json.loads(output_raw)
        summary = str(parsed.get("summary") or parsed.get("recommendation") or parsed.get("why_this_plan") or "")[:80]
    except Exception:
        summary = output_raw[:80]
    if not summary:
        summary = "Agent ran."
    if len(summary) == 80:
        summary += "…"

    status = str(last.get("status", "ok"))
    dot_color = "#35b779" if status == "ok" else "#e05d5d"

    st.markdown(
        f"""
        <div id="vm-agent-badge" style="
            position: fixed;
            bottom: 1.4rem;
            right: 1.4rem;
            width: 240px;
            background: rgba(20, 32, 43, 0.93);
            color: #fff;
            border-radius: 14px;
            padding: 0.8rem 1rem;
            box-shadow: 0 8px 32px rgba(0,0,0,0.28);
            z-index: 99999;
            font-size: 0.78rem;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255,255,255,0.08);
            cursor: pointer;
        " title="Latest agent decision" onclick="this.style.display='none'">
            <div style="display:flex;align-items:center;gap:0.45rem;margin-bottom:0.3rem;">
                <span style="width:7px;height:7px;border-radius:50%;background:{dot_color};display:inline-block;flex-shrink:0;"></span>
                <span style="color:rgba(255,255,255,0.45);font-size:0.68rem;text-transform:uppercase;letter-spacing:0.06em;">Last agent</span>
            </div>
            <div style="font-weight:700;font-size:0.82rem;margin-bottom:0.2rem;color:#fff;">{agent_name}</div>
            <div style="color:rgba(255,255,255,0.6);line-height:1.4;">{summary}</div>
            <div style="color:rgba(255,255,255,0.25);font-size:0.65rem;margin-top:0.4rem;">click to dismiss</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def app_language() -> str:
    import os
    if os.getenv("PYTEST_CURRENT_TEST"):
        return "EN"
    try:
        query_lang = st.query_params.get("lang")
        if query_lang in {"RU", "EN"}:
            st.session_state["app_language"] = query_lang
        return st.session_state.get("app_language", "RU")
    except Exception:
        return "EN"


def _sync_language() -> None:
    selected = st.session_state.get("app_language_picker", "RU")
    st.session_state["app_language"] = selected
    st.query_params["lang"] = selected


def render_app_sidebar() -> None:
    labels = {
        "RU": {
            "subtitle": "Адаптивное планирование дня",
            "language": "Язык",
            "main": "Основные разделы",
            "system": "System / Debug",
            "home": "Главная",
            "profile": "Профиль",
            "schedule": "Расписание",
            "goals": "Цели",
            "generated_plan": "Generated Plan",
            "progress": "Прогресс",
            "calendar": "Календарь",
            "voice": "Голосовой ввод",
            "checkin": "Ежедневный чек-ин",
            "traces": "Трассировка агентов",
            "memory": "Память",
            "monitoring": "Monitoring",
            "tests": "Test Suite",
            "summary": "Итоговый отчёт",
        },
        "EN": {
            "subtitle": "Adaptive day planning",
            "language": "Language",
            "main": "Main sections",
            "system": "System / Debug",
            "home": "Home",
            "profile": "Profile",
            "schedule": "Schedule",
            "goals": "Goals",
            "generated_plan": "Generated Plan",
            "progress": "Progress",
            "calendar": "Calendar",
            "voice": "Voice input",
            "checkin": "Daily check-in",
            "traces": "Agent traces",
            "memory": "Memory",
            "monitoring": "Monitoring",
            "tests": "Test Suite",
            "summary": "Session Summary",
        },
    }
    with st.sidebar:
        current = app_language()
        st.session_state.setdefault("app_language", current)
        st.session_state.setdefault("app_language_picker", current)
        if st.session_state.get("app_language_picker") != current:
            st.session_state["app_language_picker"] = current
        t = labels[current]
        st.markdown(
            f"""
            <div class="vm-sidebar-brand">ViceMe</div>
            <div class="vm-sidebar-subtitle">{t["subtitle"]}</div>
            """,
            unsafe_allow_html=True,
        )
        language = st.radio(
            t["language"],
            ["RU", "EN"],
            index=0 if current == "RU" else 1,
            horizontal=True,
            key="app_language_picker",
            on_change=_sync_language,
        )
        st.session_state["app_language"] = language
        st.query_params["lang"] = language
        t = labels[language]
        st.markdown(f'<div class="vm-sidebar-section">{t["main"]}</div>', unsafe_allow_html=True)
        st.page_link("streamlit_app.py", label=t["home"])
        st.page_link("pages/1_profile.py", label=t["profile"])
        st.page_link("pages/2_life_schedule.py", label=t["schedule"])
        st.page_link("pages/3_goal_planning.py", label=t["goals"])
        st.page_link("pages/13_generated_plan.py", label=t["generated_plan"])
        st.page_link("pages/4_progress.py", label=t["progress"])
        st.page_link("pages/7_calendar.py", label=t["calendar"])
        st.page_link("pages/8_voice_input.py", label=t["voice"])
        st.page_link("pages/9_daily_check_in.py", label=t["checkin"])
        st.markdown(f'<div class="vm-sidebar-section">{t["system"]}</div>', unsafe_allow_html=True)
        st.page_link("pages/5_agent_traces.py", label=t["traces"])
        st.page_link("pages/6_memory_life_tree.py", label=t["memory"])
        st.page_link("pages/10_monitoring.py", label=t["monitoring"])
        st.page_link("pages/11_test_suite.py", label=t["tests"])
        st.page_link("pages/12_summary.py", label=t["summary"])


def page_header(kicker: str, title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="vm-kicker">{kicker}</div>
        <h1>{title}</h1>
        <div class="vm-subtitle">{subtitle}</div>
        """,
        unsafe_allow_html=True,
    )


def metric_card(title: str, value: str, note: str) -> None:
    st.markdown(
        f"""
        <div class="vm-card">
            <div class="vm-card-title">{title}</div>
            <div class="vm-card-value">{value}</div>
            <div class="vm-card-note">{note}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def pills(items: list[str]) -> None:
    html = "".join(f'<span class="vm-pill">{item}</span>' for item in items)
    st.markdown(f'<div class="vm-pill-row">{html}</div>', unsafe_allow_html=True)
