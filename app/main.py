from __future__ import annotations

from functools import partial
from os import getenv
from time import perf_counter
import streamlit as st
from streamlit import runtime

from app.state.jobs import AnalysisJobLease, Job, JobFailure, start_job
from core.config import RESENC_UNET_MODEL_ID, load_model_config

DEFAULT_MASK_OPACITY = 0.5
DEBUG_MODE = getenv("AI_STROKE_VIEW_MODE", "preview").strip().lower() == "debug"
MODEL_LABELS = {RESENC_UNET_MODEL_ID: "ResEnc U-Net", "unet": "U-Net", "swinunetr": "SwinUNETR"}
UPLOAD_FEEDBACK_DURATION = 5
UPLOAD_FEEDBACK_MESSAGES = {"info": "This CTA is already loaded.", "success": "CTA is valid."}

st.set_page_config(page_title="AI Stroke", layout="wide", initial_sidebar_state="expanded")
st.html("""
<style>
  :root {
    --cta-notice-surface: #f9f7f1;
    --cta-menu-ink: #292c2a;
    --cta-toolbar-hover: light-dark(#e2e1dc, #424543);
    --cta-dropdown-surface: light-dark(var(--cta-notice-surface), #30332f);
    --cta-dropdown-ink: light-dark(#292c2a, #f0eee9);
    --cta-dropdown-highlight: light-dark(#edeae1, #414740);
  }
  .stApp {
    --cta-viewer-progress: #fff;
    --cta-viewer-slider-label-width: 4.2rem;
    --cta-viewer-slider-value-width: 3ch;
    --cta-viewer-slider-ink: #fbf9f6;
    --cta-viewer-slider-track: rgb(255 255 255 / 34%);
    --cta-viewer-slider-background: light-dark(#20553f, #256149);
    --cta-panel-surface: #f8f5ed;
    --cta-panel-ink: #242a28;
    --cta-panel-muted: #555f5c;
    --cta-panel-accent: #205b48;
    --app-load-cta-dark: #1472b3;
    --app-control-accent: light-dark(#205b48, #f2f0ec);
    --app-control-foreground: light-dark(#fff, #25231f);
    --app-run-green: light-dark(#205b48, #00a53c);
    --app-stop-red: light-dark(#ae293d, #d40028);
    --app-button-text: light-dark(#214b3e, #f2f0ec);
    --app-button-border: light-dark(#678678, #8f9690);
    --app-button-surface: light-dark(#f9f7f2, #2d2c28);
    --app-button-hover: light-dark(#e4eee7, #41443e);
    --app-disabled-text: light-dark(#5d625b, #adaea6);
    --app-disabled-border: light-dark(#b0b3aa, #777970);
    --app-disabled-surface: light-dark(#e8e7e1, #2c2c28);
  }
  [data-testid="stHeader"]:has([data-testid="stToolbar"]) {
    background-color: light-dark(#e7dbc5, #24231f);
    box-shadow: inset 0 -1px 0 light-dark(#cec0a6, #3a3831);
  }
  [data-testid="stAppDeployButton"] { display: none; }
  .stApp :is([data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"],
    .st-key-detection-action button):enabled {
    color: var(--app-button-text);
    border-color: var(--app-button-border);
    background-color: var(--app-button-surface);
  }
  .stApp :is([data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"],
    .st-key-detection-action button):enabled:hover {
    border-color: var(--app-button-hover-border, var(--app-button-text));
    background-color: var(--app-button-hover);
  }
  .stApp :is([data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"],
    .st-key-detection-action button):disabled {
    opacity: 1;
    color: var(--app-disabled-text);
    border-color: var(--app-disabled-border);
    background-color: var(--app-disabled-surface);
  }
  .st-key-load-cta {
    --app-button-text: #fff;
    --app-button-border: light-dark(#122c52, #629dcc);
    --app-button-surface: light-dark(#19365f, var(--app-load-cta-dark));
    --app-button-hover: light-dark(#122c52, #0e609b);
    --app-button-hover-border: light-dark(#fff, transparent);
    --app-button-focus: var(--app-button-border);
  }
  .st-key-clear-session-cache {
    --app-button-text: light-dark(#ce062c, #d40028);
    --app-button-border: light-dark(#ed153e, #d40028);
    --app-button-surface: transparent;
    --app-button-hover: light-dark(#f8dce1, #28181e);
    --app-disabled-surface: transparent;
  }
  .stApp .st-key-clear-session-cache button:enabled {
    font-weight: 600;
    & p { font-weight: inherit; }
  }
  .stApp .st-key-clear-session-cache button:enabled:hover {
    font-weight: 700;
  }
  .stApp :is([data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"],
    .st-key-detection-action button):enabled:focus-visible {
    outline: 2px solid var(--app-button-focus, var(--app-button-text));
    outline-offset: 2px;
  }
  .stApp :is([data-testid="stAlertContainer"], .cta-upload-feedback, .cta-notice-card) {
    --cta-notice-text: #183b4c;
    --cta-notice-accent: #386781;
    background-color: var(--cta-notice-surface);
    color: var(--cta-notice-text);
    border: 1px solid color-mix(in srgb, var(--cta-notice-accent) 52%, var(--cta-notice-surface));
    border-inline-start: 3px solid var(--cta-notice-accent);
  }
  .stApp :is([data-testid="stAlertContainer"]:has(> [data-testid="stAlertContentSuccess"]),
    .cta-upload-feedback[data-kind="success"]) {
    --cta-notice-text: #183f30;
    --cta-notice-accent: #367457;
  }
  .stApp :is([data-testid="stAlertContainer"]:has(> [data-testid="stAlertContentWarning"]), .cta-disclaimer) {
    --cta-notice-text: #53360e;
    --cta-notice-accent: #ae7a18;
  }
  .stApp [data-testid="stAlertContainer"]:has(> [data-testid="stAlertContentError"]) {
    --cta-notice-text: #651f31;
    --cta-notice-accent: #aa3b50;
  }
  .cta-upload-feedback {
    border-radius: .5rem;
    padding: .75rem 1rem;
    font-size: .875rem;
    line-height: 1.4;
    animation: cta-feedback-dismiss var(--cta-feedback-duration) var(--cta-feedback-delay) linear forwards;
  }
  .cta-upload-feedback { display: flex; align-items: flex-start; gap: .55rem; }
  .cta-upload-feedback span { color: var(--cta-notice-accent); }
  .stApp :is([data-testid="stAlertContainer"], .cta-notice-card) ul { margin: 0; padding-inline-start: 1.1rem; }
  .stApp :is([data-testid="stAlertContainer"], .cta-notice-card) li::marker { content: "- "; }
  @keyframes cta-feedback-dismiss {
    0%, 86% { opacity: 1; }
    100% { opacity: 0; display: none; }
  }
  @media (prefers-reduced-motion: reduce) {
    .cta-upload-feedback { animation-timing-function: step-end; }
  }
  .st-key-detection-action {
    --app-button-hover-border: light-dark(#fff, transparent);
    --app-button-text: #fff;
    --app-button-surface: var(--detection-button-color);
    --app-button-border: var(--detection-button-color);
    --app-button-hover: color-mix(in srgb, var(--detection-button-color) 85%, black);
    --app-button-focus: var(--app-control-accent);
  }
  [data-testid="stCheckbox"] label[data-selected]:not([data-disabled]):has(input[role="switch"]) > div:first-of-type > div {
    background-color: var(--app-control-foreground);
  }
  [data-testid="stMain"] {
    scrollbar-gutter: stable;
  }
  [data-testid="stMainBlockContainer"] {
    padding-top: 4rem;
    --cta-viewer-height: clamp(300px, 40vh, 420px);
  }
  [data-testid="stMainBlockContainer"]:has(.st-key-lesion-results) {
    padding-bottom: 4rem;
  }
  .st-key-cta-results-layout { container: cta-results / inline-size; }
  .st-key-cta-results-layout [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-cta-review-layout) {
    display: grid;
    grid-template-columns: minmax(0, 2fr) minmax(13rem, 1fr);
    gap: 1rem;
    align-items: start;
  }
  .st-key-cta-results-layout [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-cta-review-layout)
      > [data-testid="stColumn"] {
    width: auto;
    min-width: 0;
  }
  @container cta-results (max-width: 39rem) {
    .st-key-cta-results-layout [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-cta-review-layout) {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  .st-key-cta-review-layout {
    --cta-grid-column: max(11.5rem, 50%);
    overflow-x: auto;
  }
  .st-key-cta-review-layout [data-testid="stHorizontalBlock"] {
    display: grid;
    grid-template-columns: repeat(2, var(--cta-grid-column));
    gap: 0;
  }
  .st-key-cta-review-layout [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    position: relative;
    width: auto;
    min-width: 0;
  }
  .st-key-cta-review-layout [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {
    margin: 0 2px 2px 0;
  }
  .st-key-cta-review-layout [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {
    margin: 0 0 2px 2px;
  }
  .st-key-cta-review-lower-row [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {
    margin-block: 2px 0;
  }
  .st-key-cta-review-lower-row [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {
    margin-block: 2px 0;
  }
  .cta-notice-card {
    padding: .8rem 1rem;
    border-radius: .5rem;
    font-size: .875rem;
  }
  .cta-disclaimer { margin-top: 1.25rem; }
  .cta-notice-card h2 { display: flex; align-items: center; gap: .45rem; color: inherit;
    font-size: 1rem; margin: 0 0 .35rem; padding: 0; }
  .cta-notice-card h2 span { color: var(--cta-notice-accent); }
  .cta-notice-card li { font-size: inherit; }
  .cta-notice-card li + li { margin-top: .3rem; }
  .st-key-cta-metadata:has([data-testid="stMetric"]) {
    padding-bottom: 1rem;
  }
  .st-key-cta-status-content:has([data-testid="stProgress"], .st-key-analysis-log, [data-testid="stAlert"]) {
    padding-bottom: 1.5rem;
  }
  .st-key-cta-progress:has([data-testid="stProgress"]) {
    padding-bottom: .5rem;
  }
  .st-key-cta-status {
    block-size: var(--cta-status-height, auto);
    overflow: clip;
    overflow-anchor: none;
    transition: block-size 220ms cubic-bezier(.22, 1, .36, 1);
  }
  .st-key-cta-status > * {
    flex-shrink: 0;
  }
  @media (prefers-reduced-motion: reduce) {
    .st-key-cta-status { transition: none; }
  }
  @supports selector(::-webkit-scrollbar) {
    @media (forced-colors: none) {
      [data-testid="stMain"]:has(.st-key-lesion-results) {
        scrollbar-width: auto;
        scrollbar-color: auto;
      }
      [data-testid="stMain"]:has(.st-key-lesion-results)::-webkit-scrollbar {
        width: 10px;
        background-color: transparent;
      }
      [data-testid="stMain"]:has(.st-key-lesion-results)::-webkit-scrollbar-track-piece:vertical {
        margin-top: calc(3.75rem + min(4vh, 2rem));
        margin-bottom: min(8vh, 4rem);
      }
      [data-testid="stMain"]:has(.st-key-lesion-results)::-webkit-scrollbar-thumb:vertical {
        border-inline: 2px solid transparent;
        border-radius: 999px;
        background-clip: padding-box;
      }
      [data-testid="stMain"]:has(.st-key-lesion-results):hover::-webkit-scrollbar-thumb:vertical {
        background-color: color-mix(in srgb, currentColor 40%, transparent);
      }
      [data-testid="stMain"]:has(.st-key-lesion-results)::-webkit-scrollbar-thumb:vertical:hover {
        background-color: color-mix(in srgb, currentColor 72%, transparent);
      }
    }
  }
  .stApp [data-stale="true"] {
    opacity: 1 !important;
    transition: none !important;
    animation: none !important;
  }
  [data-testid="stProgress"] [data-testid="stProgressBarTrack"] {
    background-color: light-dark(#d2d0ca, #2d2b27);
  }
  [data-testid="stProgress"] [role="progressbar"],
  [data-testid="stProgress"] [role="progressbar"] * {
    transition: none !important;
  }
  [data-testid="stFileUploader"] button[aria-label="Add files"] { display: none; }
  [data-testid="stFileUploaderDropzone"]:has([data-testid="stFileUploaderDropzoneInstructions"]) {
    justify-content: center;
    align-items: center;
    background-color: light-dark(#f7f5f0, #282723);
    border: 1px dashed light-dark(#9ba99f, #696760);
  }
  [data-testid="stFileUploaderDropzone"]:has([data-testid="stFileUploaderDropzoneInstructions"]):focus-within {
    border-color: var(--app-control-accent);
  }
  [data-testid="stFileUploaderDropzone"] > :has(button):has([data-testid="stFileUploaderDropzoneInstructions"]) {
    display: flex;
    flex-direction: column;
    align-items: center;
    width: 100%;
  }
  [data-testid="stFileUploaderDropzoneInstructions"] {
    align-self: center;
    justify-content: center;
    text-align: center;
  }
  .stApp [data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"]:enabled {
    color: var(--app-control-foreground);
    background-color: var(--app-control-accent);
    border-color: var(--app-control-accent);
    border-radius: .375rem;
    padding-inline: 1rem;
    box-shadow: 0 1px 2px rgb(0 0 0 / 14%);
  }
  .stApp [data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"]:enabled:hover {
    background-color: color-mix(in srgb, var(--app-control-accent) 90%, black);
    border-color: var(--app-control-accent);
  }
  .stApp :is([data-testid="stHeader"] button, [data-testid="stSidebarCollapseButton"] button,
    [data-testid="stFileUploader"] button[aria-label], [data-testid="stNumberInputStepDown"],
    [data-testid="stNumberInputStepUp"], [data-testid="stElementToolbar"] button,
    [data-testid="stCode"] button, button[aria-haspopup="listbox"]):enabled {
    color: var(--app-button-text);
    &:not([aria-haspopup="listbox"]):hover {
      background-color: var(--app-button-hover);
    }
    &:focus-visible {
      outline: 2px solid var(--app-button-text);
      outline-offset: -2px;
    }
  }
  .stApp :is([data-testid="stNumberInputStepDown"], [data-testid="stNumberInputStepUp"]):disabled {
    color: var(--app-disabled-text);
  }
  .stApp :is([data-testid="stElementToolbar"], [data-testid="stCode"]) button:enabled {
    background-color: var(--app-button-surface);
  }
  .stApp :is([data-testid="stHeader"] button, [data-testid="stSidebarCollapseButton"] button) {
    --app-button-hover: var(--cta-toolbar-hover);
  }
  section[data-testid="stSidebar"] {
    transition: transform 320ms cubic-bezier(.22, 1, .36, 1),
                min-width 320ms cubic-bezier(.22, 1, .36, 1),
                max-width 320ms cubic-bezier(.22, 1, .36, 1) !important;
  }
  [data-testid="stSidebarHeader"] {
    position: sticky;
    top: 0;
    z-index: 1001;
    background-color: light-dark(#eae0cf, #20201d);
  }
  [data-testid="stSidebar"][data-collapsed="false"] [data-testid="stSidebarCollapseButton"] {
    position: absolute !important;
    top: calc(100% + 2.75rem);
    right: .75rem;
    translate: 0 -50%;
    visibility: visible !important;
  }
  [data-testid="stSidebarCollapseButton"] button {
    width: 2rem;
    height: 2rem;
    border-radius: 50%;
    background: transparent;
    transition: background-color 90ms ease;
  }
  [data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"],
  [data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] {
    width: 1.5rem;
    height: 1.5rem;
    flex: none;
    font-size: 0;
    line-height: 0;
    overflow: hidden;
    background-color: currentColor;
    mask: var(--sidebar-icon) center / contain no-repeat;
  }
  [data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"] {
    --sidebar-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M6 6l12 12M18 6L6 18' fill='none' stroke='black' stroke-width='2.5' stroke-linecap='round'/%3E%3C/svg%3E");
  }
  [data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] {
    --sidebar-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M9 4l7 8-7 8' fill='none' stroke='black' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
    background-color: var(--app-button-text);
  }
  [data-testid="stExpandSidebarButton"] {
    position: fixed !important;
    left: 0 !important;
    top: 50% !important;
    width: 8px !important;
    height: min(224px, 48vh) !important;
    padding: 0 !important;
    border: 1px solid transparent !important;
    border-left: 0 !important;
    border-radius: 0 11px 11px 0 !important;
    background: transparent !important;
    opacity: 0;
    transform: translateY(-50%);
    transition: width 110ms ease, opacity 110ms ease, background-color 90ms ease !important;
    z-index: 1002 !important;
  }
  [data-testid="stExpandSidebarButton"]:hover,
  [data-testid="stExpandSidebarButton"]:focus-visible {
    width: 30px !important;
    opacity: 1;
    background-color: var(--cta-toolbar-hover) !important;
    border-color: light-dark(#a5a59f, #777972) !important;
  }
  @media (prefers-reduced-motion: reduce) {
    :is([data-testid="stSidebarCollapseButton"] button, [data-testid="stExpandSidebarButton"]) {
      transition: none !important;
    }
  }
  [data-testid="stMetricLabel"] {
    font-size: .9rem !important;
  }
  [data-testid="stMetricValue"] {
    font-size: clamp(1rem, 1vw, 1rem) !important;
    line-height: 1 !important;
  }
  .st-key-detection-threshold-editor [data-testid="stNumberInputField"] {
    padding: 0;
    text-align: center;
    font-size: .85rem;
    font-variant-numeric: tabular-nums;
  }
  /* Let the native dropdown trigger handle clicks across the whole read-only field. */
  [data-testid="stSelectbox"] div:has(> input[role="combobox"]) {
    --app-button-text: var(--cta-dropdown-ink);
    background-color: var(--cta-dropdown-surface);
    transition: background-color 120ms ease, border-color 120ms ease;
  }
  [data-testid="stSelectbox"] div:has(> input[role="combobox"]:is(:disabled, [aria-disabled="true"])) {
    --cta-dropdown-ink: light-dark(#625f56, #b9bbb2);
    background-color: light-dark(#e5e0d5, #252824);
    border-color: light-dark(#c5beb0, #444a42);
    cursor: not-allowed;
  }
  [data-testid="stSelectbox"] input[role="combobox"] { color: var(--cta-dropdown-ink); }
  [data-testid="stSelectbox"] input[role="combobox"]:disabled {
    -webkit-text-fill-color: var(--cta-dropdown-ink);
  }
  @media (prefers-reduced-motion: reduce) {
    [data-testid="stSelectbox"] div:has(> input[role="combobox"]) { transition: none; }
  }
  :is(.st-key-detection_model, .st-key-detection_device) input[role="combobox"] {
    padding-inline-end: 2.5rem;
    user-select: none;
  }
  :is(.st-key-detection_model, .st-key-detection_device) button[aria-haspopup="listbox"] {
    position: absolute;
    inset: 0;
    justify-content: flex-end;
  }
  :is([data-testid="stMainMenuPopover"], [data-testid="stTooltipContent"], [data-testid="stTooltipErrorContent"]) {
    background-color: var(--cta-notice-surface);
    color: var(--cta-menu-ink);
    color-scheme: light;
  }
  [data-testid="stSelectboxVirtualDropdown"] {
    background-color: var(--cta-dropdown-surface);
    color: var(--cta-dropdown-ink);
    color-scheme: light;
  }
  :root[data-cta-theme="dark"] [data-testid="stSelectboxVirtualDropdown"] {
    color-scheme: dark;
  }
  [data-testid="stSelectboxVirtualDropdown"] [role="option"] { color: var(--cta-dropdown-ink); }
  [data-testid="stSelectboxVirtualDropdown"] [role="option"][aria-selected="true"],
  [data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover {
    background-color: var(--cta-dropdown-highlight);
  }
  [data-testid="stMainMenuPopover"] :is(button, a) {
    color: var(--cta-menu-ink);
  }
  [data-testid="stMainMenuPopover"] :is(button, a):hover {
    background-color: #edeae1;
  }
  .st-key-detection-threshold-editor [data-testid="stNumberInputContainer"] div:has(> [data-testid="stNumberInputStepDown"]) {
    display: none;
  }
  @supports (position-anchor: --threshold-thumb) {
    .st-key-detection-threshold-field { position: relative; }
    .st-key-detection-threshold-field [data-testid="stSliderThumbValue"] {
      anchor-name: --threshold-thumb;
    }
    .st-key-detection-threshold-editor {
      position: absolute;
      position-anchor: --threshold-thumb;
      left: clamp(1.7rem, anchor(center), calc(100% - 1.7rem));
      top: anchor(center);
      width: 3.4rem;
      translate: -50% -50%;
      z-index: 1;
    }
    .st-key-detection-threshold-editor [data-testid="stNumberInputContainer"] {
      min-height: 1.5rem;
      height: 1.5rem;
    }
    .st-key-detection-threshold-editor [data-testid="stNumberInputContainer"]:not(:focus-within) {
      opacity: 0;
    }
    .st-key-detection-threshold-field:has(.st-key-detection-threshold-editor input:focus)
      [data-testid="stSliderThumbValue"] {
      visibility: hidden;
    }
  }
</style>
<script>
  (() => {
    const path = window.location.pathname;
    const initializedKey = `aiStroke.themeInitialized:${path}`;
    const themeKey = `stActiveTheme-${path}-v2`;
    const options = new URLSearchParams(window.location.search).getAll("embed_options");
    if (options.includes("dark_theme") || options.includes("light_theme")) return;
    try {
      if (localStorage.getItem(initializedKey)) return;
      localStorage.setItem(initializedKey, "1");
      const theme = localStorage.getItem(themeKey);
      if (theme === '"Light"' || theme === '"Dark"') return;
      localStorage.setItem(themeKey, '"Light"');
      // Streamlit reads the stored theme at startup.
      if (getComputedStyle(document.querySelector(".stApp")).colorScheme === "dark") {
        window.location.reload();
      }
    } catch (error) {
      if (error.name !== "SecurityError" && error.name !== "QuotaExceededError") throw error;
    }
  })();
  (() => {
    const key = Symbol.for("aiStroke.dropdownTheme");
    const app = document.querySelector(".stApp");
    if (!app || document[key] === app) return;
    document[key] = app;
    // Streamlit mounts the select menu outside .stApp, so it cannot inherit its color scheme.
    const sync = () => {
      document.documentElement.dataset.ctaTheme = getComputedStyle(app).colorScheme === "dark" ? "dark" : "light";
    };
    sync();
    new MutationObserver(sync).observe(app, { attributes: true, attributeFilter: ["class", "style"] });
  })();
  (() => {
    const key = Symbol.for("aiStroke.selectMinimumVolume");
    if (document[key]) return;
    document[key] = true;
    document.addEventListener("click", event => {
      if (event.target.matches?.(':is(.st-key-detection_min_volume, .st-key-detection_max_volume) [data-testid="stNumberInputField"]')) {
        event.target.select();
      }
    });
  })();
  (() => {
    const key = Symbol.for("aiStroke.resizeStatus");
    const main = document.querySelector('[data-testid="stMainBlockContainer"]');
    if (document[key] || !main) return;
    document[key] = true;
    let content;
    const resize = new ResizeObserver(([entry]) => {
      const status = entry.target.closest(".st-key-cta-status");
      status?.style.setProperty("--cta-status-height", `${entry.target.offsetHeight}px`);
    });
    const observeContent = () => {
      if (content?.isConnected) return;
      if (content) resize.unobserve(content);
      content = main.querySelector(".st-key-cta-status-content");
      if (content) resize.observe(content);
    };
    new MutationObserver(observeContent).observe(main, { childList: true, subtree: true });
    observeContent();
  })();
</script>
""", unsafe_allow_javascript=True)
st.title("AI Stroke")



def default_slice_index(size, is_axial):
    return min(3 * size // 4, size - 1) if is_axial else size // 2


def viewer_axes(volume):
    orientation = volume.orientation or ("R", "A", "S")
    return [
        (title, next((axis for axis, code in enumerate(orientation) if code in codes), fallback))
        for title, codes, fallback in (("Axial", "SI", 2), ("Coronal", "AP", 1), ("Sagittal", "LR", 0))
    ]


def center_slices_on_region(region, shape):
    center = (region.center_i, region.center_j, region.center_k)
    set_review_slices(tuple(min(max(round(coordinate), 0), size - 1) for coordinate, size in zip(center, shape)))


def set_review_slices(indices):
    state = st.session_state
    state.slice_navigation = state.get("slice_navigation", 0) + 1
    for axis, index in enumerate(indices):
        state[f"slice_{axis}"] = index


def clear_analysis():
    state = st.session_state
    if job := state.pop("analysis_job", None):
        job.cancelled.set()
    for key in ("analysis", "analysis_id", "analysis_status", "analysis_toast",
                "analysis_progress_job_id", "analysis_progress", "analysis_job_lease",
                "volume_preview_mask", "volume_target", "selected_lesion_id"):
        state.pop(key, None)


def clear_cta():
    state = st.session_state
    if upload := state.get("upload_job"):
        upload.discarded = True
    clear_analysis()
    for key in ("volume", "volume_id", "upload_id", "upload_notice", "upload_feedback",
                "window_level", "window_width", "viewer_volume", "volume_preview", "volume_preview_window",
                "mask_opacity", "show_mask",
                "slice_0", "slice_1", "slice_2", "slice_navigation",
                "slice_request_0", "slice_request_1", "slice_request_2"):
        state.pop(key, None)


def analysis_ready_to_accept(job):
    # Give even a fast cached job its first progress update before publishing results.
    return job is not None and not job.paused.is_set() and job.future.done() and (
        job.discarded or st.session_state.get("analysis_progress_job_id") == job.id
    )


def accept_finished_jobs():
    state = st.session_state
    upload = state.get("upload_job")
    if upload is not None and upload.future.done():
        del state.upload_job
        result = upload.future.result()
        if not upload.discarded:
            if isinstance(result, JobFailure):
                state.upload_notice = result
            else:
                clear_cta()
                volume, warnings, level, width, viewer_volume = result
                state.update(volume=volume, volume_id=upload.id, upload_id=upload.volume_id,
                             window_level=level, window_width=width, upload_notice=warnings,
                             viewer_volume=viewer_volume, upload_feedback=("success", perf_counter()))
                for title, axis in viewer_axes(volume):
                    state[f"slice_{axis}"] = default_slice_index(volume.data.shape[axis], title == "Axial")

    job = state.get("analysis_job")
    if not analysis_ready_to_accept(job):
        return
    del state.analysis_job
    state.pop("analysis_job_lease", None)
    state.pop("analysis_progress_job_id", None)
    if job.discarded or state.get("volume_id") != job.volume_id:
        return
    result = job.future.result()
    if not isinstance(result, JobFailure):
        previous = state.get("analysis")
        state.analysis = result
        state.analysis_id = job.id
        state.pop("volume_preview_mask", None)
        state.pop("volume_target", None)
        state.pop("selected_lesion_id", None)
        if not job.reprocess_only or previous is None or previous.lesions.empty:
            state.show_mask = state.get("show_mask", True) if DEBUG_MODE else True
            if not result.lesions.empty:
                largest = result.lesions.loc[result.lesions["voxel_count"].idxmax()]
                center_slices_on_region(largest, state.volume.data.shape)
                if not DEBUG_MODE and state.get("mask_opacity") == 0:
                    state.mask_opacity = DEFAULT_MASK_OPACITY
        job.report(1, "Analysis complete")
        job.log("SUCCESS", f"Analysis committed in {perf_counter() - job.started:.2f} seconds; "
                f"detected {len(result.lesions)} suspicious regions.")
        state.analysis_toast = (job.id, f"Completed on {result.device_label}.")
    status = result if isinstance(result, JobFailure) else result.device_label
    state.pop("analysis_progress", None)
    state.analysis_status = (job.snapshot()[-1], status)


def has_page_jobs():
    return any(st.session_state.get(name) is not None for name in ("upload_job", "analysis_job"))


def submit_detection():
    state = st.session_state
    volume = state.get("volume")
    if volume is None or has_page_jobs():
        return
    min_volume = state.detection_min_volume_value if state.detection_filter else 0.0
    max_volume = state.get("detection_max_volume_value") if state.detection_filter else None
    if max_volume is not None and max_volume < min_volume:
        return
    from app.state.analysis_worker import run_analysis_process
    from app.state.tasks import cached_analysis_matches

    config = load_model_config(model_id=state.detection_model)
    device = state.detection_device
    threshold = state.detection_threshold
    cached = state.get("analysis")
    reprocess_only = cached_analysis_matches(cached, state.volume_id, config, device)
    job = Job(volume_id=state.volume_id, reprocess_only=reprocess_only)
    state.pop("analysis_status", None)
    state.pop("upload_feedback", None)
    state.analysis_job = job
    state.analysis_job_lease = AnalysisJobLease(job)
    start_job(job, run_analysis_process, volume, config, device, threshold, min_volume, cached, max_volume)


def toggle_detection():
    state = st.session_state
    job = state.get("analysis_job")
    if job is None:
        submit_detection()
    elif job.paused.is_set():
        job.log("INFO", "Detection resumed.")
        job.paused.clear()
    else:
        job.paused.set()
        job.log("INFO", "Detection paused.")
        state.analysis_progress = job.snapshot()


def show_progress(snapshot, *, paused=False):
    percent, message, since, _ = snapshot
    if paused:
        message = f"Paused · {message}"
    else:
        message = f"{message} ({perf_counter() - since:.1f} s)"
    st.progress(percent, text=f"{percent}% · {message}")


def render_operation_status():
    state = st.session_state
    upload = state.get("upload_job")
    job = state.get("analysis_job")
    debug_preview = is_debug_preview(state)
    if (upload is not None and upload.future.done()) or analysis_ready_to_accept(job):
        st.rerun()
    active = job is not None and not job.discarded
    paused = active and job.paused.is_set()
    snapshot = None
    if active:
        snapshot = (state.get("analysis_progress") if paused else None) or job.snapshot()
    status = state.get("analysis_status")
    with st.container(key="cta-progress", gap=None):
        if upload is not None and not upload.discarded:
            show_progress(upload.snapshot())
        if snapshot is not None:
            show_progress(snapshot, paused=paused)
        elif debug_preview and upload is None and status is None:
            st.progress(0, text="0% · Ready to run detection")
        if active:
            state.analysis_progress_job_id = job.id

    failure = status[1] if status and isinstance(status[1], JobFailure) else None
    if not (active or failure or (debug_preview and status is None)):
        return
    from app.components.analysis_log import mount_analysis_log

    logs = snapshot[-1] if active else status[0] if status else "Ready to run detection."
    with st.container(key="cta-analysis-status"):
        mount_analysis_log(key="analysis-log", data=dict(text=logs, active=active, expanded=debug_preview))
        if failure is not None and not active:
            st.error(notice_markdown(f"Analysis failed: {failure.message}"))
            with st.expander("Error details"):
                st.code(failure.traceback, language="text")


def slice_context(state):
    return f"{state.volume_id}:{state.get('analysis_id')}:{state.get('slice_navigation', 0)}"


def update_slice_position(axis, event):
    state = st.session_state
    request = state.get(f"cta-viewer-{axis}", {}).get(event)
    volume = state.get("volume")
    if volume is None or not isinstance(request, dict) or request.get("context") != slice_context(state):
        return
    index = request.get("index")
    if type(index) is not int or not 0 <= index < volume.data.shape[axis]:
        return
    if event == "position":
        state[f"slice_{axis}"] = index
    else:
        state[f"slice_request_{axis}"] = request


def viewer_media_url(content, slot, identifier, *, mime_type="application/octet-stream", extension="gz"):
    if content is None:
        return None
    # Register on full reruns so the session retains its media references.
    url = runtime.get_instance().media_file_mgr.add(
        content, mime_type, f"cta-viewer-{slot}", file_name=f"{identifier}.{extension}",
    )
    base = st.get_option("server.baseUrlPath").strip("/")
    return f"/{base}{url}" if base else url


@st.fragment
def render_slice(title, axis, volume_url, mask_url):
    from app.components.slice_viewer import mount_slice
    from visualization.slices import MASK_RGB, slice_batch_indices, slice_rasters

    state = st.session_state
    volume = state.volume
    key = f"slice_{axis}"
    size = volume.data.shape[axis]
    index = state.setdefault(key, default_slice_index(size, title == "Axial"))
    context = slice_context(state)
    request = state.pop(f"slice_request_{axis}", None)
    if request is not None and request["context"] == context:
        frame_index = request["index"]
        reply = request.get("id")
    else:
        frame_index = index
        reply = None
    analysis = state.get("analysis")
    labels = analysis.labels if analysis else None
    height, width = (volume.data.shape[i] for i in reversed(range(3)) if i != axis)
    needs_streaming = volume_url is None or (labels is not None and not analysis.lesions.empty and mask_url is None)
    direction = request.get("direction", 0) if reply is not None else 0
    indices = slice_batch_indices(frame_index, size, width * height, direction) if needs_streaming or reply is not None else (frame_index,)
    frames = [[i, *slice_rasters(volume.data, labels, axis, i, state.window_level, state.window_width)]
              for i in indices]
    mount_slice(
        key=f"cta-viewer-{axis}",
        data=dict(
            frames=frames, reply=reply, context=context,
            title=title, index=index, maximum=size - 1, axis=axis, shape=list(volume.data.shape),
            volume=state.volume_id, navigation=state.get("slice_navigation", 0),
            analysis=state.get("analysis_id"), width=width, height=height,
            volumeUrl=volume_url, maskUrl=mask_url, maskColor=list(MASK_RGB),
            hasMask=analysis is not None and not analysis.lesions.empty,
        ),
        on_position_change=partial(update_slice_position, axis, "position"),
        on_slice_request_change=partial(update_slice_position, axis, "slice_request"),
    )


def apply_mask_controls():
    state = st.session_state
    settings = state.get("cta-mask-settings", {}).get("settings")
    if not isinstance(settings, dict) or settings.get("volume") != state.get("volume_id"):
        return
    show, opacity = settings.get("show"), settings.get("opacity")
    if isinstance(show, bool) and isinstance(opacity, (float, int)) and 0 <= opacity <= 1:
        state.show_mask = show
        state.mask_opacity = opacity


@st.fragment
def render_mask_controls():
    from app.components.volume_viewer import mount_mask_controls

    state = st.session_state
    with st.container(key="cta-mask-controls"):
        mount_mask_controls(
            key="cta-mask-settings", on_settings_change=apply_mask_controls,
            data=dict(volume=state.volume_id, show=state.get("show_mask", True),
                      opacity=state.get("mask_opacity", DEFAULT_MASK_OPACITY)),
        )


def select_lesion():
    state = st.session_state
    analysis = state.get("analysis")
    selection = state.get("cta-lesion-panel", {}).get("selected")
    if not analysis or not isinstance(selection, dict) or selection.get("analysis") != state.get("analysis_id"):
        return
    if selection.get("id") is None:
        state.pop("volume_target", None)
        state.pop("selected_lesion_id", None)
        return
    matches = analysis.lesions.loc[analysis.lesions["lesion_id"] == selection.get("id")]
    if matches.empty:
        return
    from postprocessing.measurements import lesion_focus_voxel

    region = matches.iloc[0]
    target = lesion_focus_voxel(analysis.labels, state.volume.affine, region)
    if target is not None:
        set_review_slices(target)
        state.volume_target = target
        state.selected_lesion_id = int(region.lesion_id)


def render_lesion_results(analysis):
    from app.components.lesion_results import mount_lesion_results

    state = st.session_state
    lesions = analysis.lesions
    if "mean_diameter_mm" not in lesions:
        from postprocessing.measurements import lesion_bounds

        # Derive the measurement for results already cached in a running session.
        spacing = state.volume.spacing
        lesions = lesions.assign(mean_diameter_mm=[
            sum((high - low) * size for (low, high), size in zip(lesion_bounds(region), spacing)) / 3
            for region in lesions.itertuples()
        ])
    regions = [
        dict(id=int(region.lesion_id), max=float(region.max_diameter_mm),
             mean=float(region.mean_diameter_mm), volume=float(region.volume_mm3))
        for region in lesions.sort_values("max_diameter_mm", ascending=False, kind="stable").itertuples()
    ]
    with st.container(key="lesion-results"):
        mount_lesion_results(key="cta-lesion-panel", on_selected_change=select_lesion,
                             data=dict(analysis=state.analysis_id, regions=regions,
                                       selected=state.get("selected_lesion_id")))


def sync_threshold_editor():
    st.session_state["detection-threshold-editor"] = st.session_state.detection_threshold


def apply_threshold_editor():
    state = st.session_state
    entered = state["detection-threshold-editor"]
    threshold = state.detection_threshold if entered is None else round(entered, 2)
    state.detection_threshold = threshold
    state["detection-threshold-editor"] = threshold


def save_volume_limit(key):
    st.session_state[f"{key}_value"] = st.session_state[key]


@st.fragment
def render_detection_settings(base_model_config, disabled):
    state = st.session_state
    if "detection_model" in state and state.detection_model not in MODEL_LABELS:
        state.detection_model = RESENC_UNET_MODEL_ID
    model_choice = st.selectbox("Model", list(MODEL_LABELS),
                                format_func=MODEL_LABELS.__getitem__,
                                key="detection_model", filter_mode=None, disabled=disabled)
    config = base_model_config if model_choice == base_model_config.model_id else load_model_config(model_id=model_choice)
    st.selectbox("Device", ["auto", "gpu", "cpu"],
                 format_func=lambda device: "Auto" if device == "auto" else device.upper(),
                 help="Auto uses CUDA when available and falls back to CPU.",
                 key="detection_device", filter_mode=None, disabled=disabled)

    state.setdefault("detection_threshold", float(config.threshold))
    state.setdefault("detection-threshold-editor", state.detection_threshold)
    with st.container(key="detection-threshold-field"):
        st.slider("Probability threshold", 0.0, 1.0, step=0.01, format="%.2f",
                  key="detection_threshold", on_change=sync_threshold_editor, disabled=disabled)
        st.number_input("Enter probability threshold", 0.0, 1.0, step=0.01, format="%.2f",
                        key="detection-threshold-editor", label_visibility="collapsed",
                        on_change=apply_threshold_editor, disabled=disabled)

    state.setdefault("detection_min_volume_value", float(config.min_component_mm3))
    if st.toggle("Filter", key="detection_filter", disabled=disabled):
        state.setdefault("detection_min_volume", state.detection_min_volume_value)
        state.setdefault("detection_max_volume", state.get("detection_max_volume_value"))
        minimum = st.number_input("Minimum volume (mm³)", min_value=0.0, step=1.0,
                                  key="detection_min_volume", on_change=save_volume_limit,
                                  args=("detection_min_volume",), disabled=disabled)
        maximum = st.number_input("Maximum volume (mm³)", min_value=0.0, value=None, step=1.0,
                                  placeholder="No limit", key="detection_max_volume", on_change=save_volume_limit,
                                  args=("detection_max_volume",), disabled=disabled)
        if maximum is not None and maximum < minimum:
            st.warning("Maximum volume must be at least the minimum volume.")
    if config.missing_artifacts():
        st.warning("Required model artifacts are missing. See the main panel.")


def notice_markdown(*messages):
    lines = [line.strip() for message in messages for line in message.splitlines() if line.strip()]
    return "\n".join(f"- {line}" for line in lines) if len(lines) > 1 else "\n".join(lines)


def render_upload_feedback():
    state = st.session_state
    if feedback := state.get("upload_feedback"):
        kind, shown_at = feedback
        elapsed = perf_counter() - shown_at
        if elapsed >= UPLOAD_FEEDBACK_DURATION:
            state.pop("upload_feedback", None)
            return
        # Keep the original deadline when a sidebar or page update redraws the notice.
        st.html(
            f'<div class="cta-upload-feedback" role="status" data-kind="{kind}" data-shown-at="{shown_at:.6f}" '
            f'style="--cta-feedback-duration: {UPLOAD_FEEDBACK_DURATION}s; --cta-feedback-delay: {-elapsed:.6f}s">'
            f'<span aria-hidden="true">ⓘ</span>{UPLOAD_FEEDBACK_MESSAGES[kind]}</div>'
        )


def render_sidebar(base_model_config):
    state = st.session_state
    analysis_job = state.get("analysis_job")
    paused = analysis_job is not None and analysis_job.paused.is_set()
    running = analysis_job is not None and not paused
    with st.sidebar:
        st.header("Data and model")
        with st.form("cta_upload_form", border=False):
            uploaded = st.file_uploader("CTA 3D (.nii, .nii.gz)", type=["nii", "gz"],
                                        disabled=analysis_job is not None)
            load_cta = st.form_submit_button(
                "Load CTA", key="load-cta", width="stretch", disabled=has_page_jobs(),
            )
        already_loaded = uploaded and load_cta and state.get("upload_id") == uploaded.file_id
        if already_loaded:
            state.upload_feedback = ("info", perf_counter())
        elif uploaded and load_cta and not has_page_jobs():
            from app.state.tasks import prepare_upload

            buffer = uploaded.getbuffer()
            state.pop("upload_notice", None)
            state.pop("upload_feedback", None)
            job = Job(volume_id=uploaded.file_id)
            state.upload_job = job
            start_job(job, prepare_upload, uploaded.name, buffer)

        render_detection_settings(base_model_config, disabled=analysis_job is not None)
        detection_color = "var(--app-stop-red)" if running else "var(--app-run-green)"
        st.html(f"""
          <style>
            .st-key-detection-action {{
              --detection-button-color: {detection_color};
            }}
          </style>
        """)
        st.button(
            "Stop" if running else "Continue" if paused else "Run detection",
            type="primary", width="stretch",
            key="detection-action",
            disabled=analysis_job is None and (state.get("volume") is None or has_page_jobs()),
            on_click=toggle_detection,
        )
        st.button(
            "Clear session cache", key="clear-session-cache", on_click=clear_cta, width="stretch",
            disabled=state.get("volume") is None and not has_page_jobs(),
        )

        with st.container(key="cta-upload-status"):
            upload_notice = state.get("upload_notice")
            if isinstance(upload_notice, JobFailure):
                st.error(notice_markdown(upload_notice.message))
            elif upload_notice:
                st.warning(notice_markdown(*upload_notice))
            render_upload_feedback()


def volume_preview_data(volume, analysis):
    from app.components.volume_viewer import three_module_bytes
    from visualization.slices import MASK_RGB
    from visualization.volume_preview import pack_mask_preview, pack_volume_preview

    state = st.session_state
    # A wider display-only window keeps contrast-enhanced structures and dense bone distinct.
    window_low = state.window_level - state.window_width / 2
    window_high = state.window_level + state.window_width / 2
    intensity_range = (-180.0, max(3071.0, window_high))
    # Map already-normalized images through their existing display window.
    preview_window = (window_low, window_high) if -2 <= window_low < window_high <= 2 else intensity_range
    preview_key = (*preview_window, 16)
    if "volume_preview" not in state or state.get("volume_preview_window") != preview_key:
        state.volume_preview_window = preview_key
        state.pop("volume_preview_mask", None)
        low, high = preview_window
        try:
            state.volume_preview = pack_volume_preview(volume, (low + high) / 2, high - low)
        except (MemoryError, ValueError):
            state.volume_preview = None
    if state.volume_preview is None:
        return None

    packed, shape, affine = state.volume_preview
    has_mask = analysis is not None and not analysis.lesions.empty
    if has_mask and "volume_preview_mask" not in state:
        state.volume_preview_mask = None
        try:
            state.volume_preview_mask = pack_mask_preview(analysis.labels, shape)
        except (MemoryError, ValueError):
            pass
    mask = state.get("volume_preview_mask") if has_mask else None
    analysis_id = state.get("analysis_id")
    return dict(
        libraryUrl=viewer_media_url(three_module_bytes(), "three", "three", mime_type="text/javascript", extension="js"),
        volumeUrl=viewer_media_url(packed, "3d-volume", state.volume_id),
        maskUrl=viewer_media_url(mask, "3d-mask", analysis_id),
        volume=state.volume_id, analysis=analysis_id, shape=list(shape), affine=affine.tolist(),
        intensityRange=list(intensity_range), maskColor=list(MASK_RGB), hasMask=has_mask,
    )


def render_volume_preview(preview):
    if preview is None:
        st.info("The 3D volume is unavailable. You can still review the CTA in the slice viewers.",
                icon=":material/info:")
        return
    if preview["hasMask"] and preview["maskUrl"] is None:
        st.warning("The 3D mask is unavailable. You can still review the mask in the slice viewers.")
    from app.components.volume_viewer import mount_volume

    state = st.session_state
    target = state.get("volume_target")
    if target is not None:
        target = [(coordinate + .5) * size / source_size - .5
                  for coordinate, size, source_size in zip(target, preview["shape"], state.volume.data.shape)]
    mount_volume(
        key="cta-volume-renderer",
        data=dict(preview, navigation=state.get("slice_navigation", 0), target=target),
    )


def is_debug_preview(state):
    return DEBUG_MODE and state.get("volume") is not None and state.get("analysis") is None


@st.fragment
def render_review(axes, volume_url, mask_url, preview):
    axial, coronal, sagittal = axes
    analysis = st.session_state.get("analysis")
    with st.container(key="cta-results-layout", gap=None):
        viewer_column, results_column = st.columns([2, 1])
        with viewer_column, st.container(key="cta-review-layout", gap=None):
            axial_column, volume_column = st.columns(2)
            with axial_column:
                render_slice(*axial, volume_url, mask_url)
            with st.container(key="cta-review-lower-row", gap=None):
                for column, (title, axis) in zip(st.columns(2), (coronal, sagittal)):
                    with column:
                        render_slice(title, axis, volume_url, mask_url)
            with volume_column:
                render_volume_preview(preview)
        if analysis is not None:
            with results_column:
                render_lesion_results(analysis)
                render_mask_controls()


def render_cta_workspace(volume, base_model_config):
    state = st.session_state
    if volume is None:
        with st.container(key="cta-upload-hint"):
            st.html("""
              <section class="cta-notice-card" aria-labelledby="cta-information-title">
                <h2 id="cta-information-title"><span aria-hidden="true">ⓘ</span> Info</h2>
                <ul>
                  <li>Select a 3D CTA file in the sidebar to begin.</li>
                  <li>Data is processed locally only.</li>
                </ul>
              </section>
            """)
        model_config = (base_model_config if state.detection_model == base_model_config.model_id
                        else load_model_config(model_id=state.detection_model))
        missing = model_config.missing_artifacts()
        if missing:
            with st.expander("Required model artifacts", expanded=True):
                st.code("\n".join(missing))
        st.stop()

    analysis = state.get("analysis")
    volume_url = viewer_media_url(state.get("viewer_volume"), "volume", state.volume_id)
    mask_url = viewer_media_url(getattr(analysis, "viewer_mask", None), "mask", state.get("analysis_id"))
    axes = viewer_axes(volume)
    if DEBUG_MODE or analysis is not None:
        render_review(axes, volume_url, mask_url, volume_preview_data(volume, analysis))
        if analysis is not None:
            st.html("""
              <section class="cta-notice-card cta-disclaimer" aria-labelledby="cta-disclaimer-title">
                <h2 id="cta-disclaimer-title"><span aria-hidden="true">&#9888;&#xfe0e;</span> Disclaimer</h2>
                <ul>
                  <li>These results are for early screening only. Have a qualified healthcare professional review them.</li>
                  <li>Only qualified healthcare professionals can make decisions about surgery or other treatment.</li>
                  <li>Your scans and results are processed on this device. The app keeps no permanent copies
                      and does not use your data to train its models.</li>
                </ul>
              </section>
            """)
    else:
        for column, (title, axis) in zip(st.columns(3), axes):
            with column:
                render_slice(title, axis, volume_url, mask_url)
    if toast := state.pop("analysis_toast", None):
        from app.components.completion_toast import completion_toast

        job_id, message = toast
        completion_toast(key=f"analysis-toast-{job_id}", data={"message": message})


def main():
    accept_finished_jobs()
    try:
        base_model_config = load_model_config()
    except Exception as exc:
        st.error(notice_markdown(f"Could not read config/model.yaml: {exc}"))
        st.stop()

    render_sidebar(base_model_config)
    # Register after processing submits so polling begins in the same run as the job.
    job = st.session_state.get("analysis_job")
    polling = st.session_state.get("upload_job") is not None or (job is not None and not job.paused.is_set())
    show_status = st.fragment(run_every=0.20 if polling else None)(render_operation_status)
    volume = st.session_state.get("volume")
    with st.container(key="cta-layout", gap=None):
        with st.container(key="cta-metadata", gap=None):
            if volume is not None:
                meta_cols = st.columns(4)
                meta_cols[0].metric("Shape", " × ".join(map(str, volume.data.shape)))
                meta_cols[1].metric("Spacing (mm)", " × ".join(f"{v:.3g}" for v in volume.spacing))
                meta_cols[2].metric("Orientation", "".join(volume.orientation or ("?", "?", "?")))
                meta_cols[3].metric("Data type", str(volume.data.dtype))
        with st.container(key="cta-status", gap=None):
            with st.container(key="cta-status-content", gap=None):
                show_status()
        with st.container(key="cta-workspace"):
            render_cta_workspace(volume, base_model_config)


main()
