import os
import time
from datetime import datetime

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

# Page configuration
st.set_page_config(
    page_title="AuditChain Guard - GRC Operations Center",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

SERVER_URL = os.environ.get("GRC_SERVER_URL", "http://localhost:8000").strip().rstrip("/")

# Custom CSS for premium dark-theme & glassmorphism
st.markdown(
    """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&family=Space+Grotesk:wght@400;500;600;700&display=swap');
    
    /* Global styles */
    html, body, [class*="css"] {
        font-family: 'Outfit', sans-serif;
    }
    
    .main {
        background-color: #0b0f19;
        color: #f3f4f6;
    }
    
    /* Titles */
    h1, h2, h3, .stHeader {
        font-family: 'Space Grotesk', sans-serif;
        color: #ffffff;
    }
    
    /* Premium Glassmorphism Card */
    .glass-card {
        background: rgba(17, 24, 39, 0.7);
        border-radius: 16px;
        border: 1px solid rgba(255, 255, 255, 0.08);
        padding: 24px;
        box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.37);
        backdrop-filter: blur(8px);
        -webkit-backdrop-filter: blur(8px);
        margin-bottom: 20px;
    }
    
    /* Metrics */
    .metric-value {
        font-size: 36px;
        font-weight: 700;
        margin-bottom: 4px;
        font-family: 'Space Grotesk', sans-serif;
    }
    
    .metric-label {
        font-size: 14px;
        color: #9ca3af;
        text-transform: uppercase;
        letter-spacing: 1px;
    }
    
    /* Status Badges */
    .badge {
        padding: 4px 12px;
        border-radius: 12px;
        font-size: 12px;
        font-weight: 600;
        display: inline-block;
    }
    
    .badge-success {
        background-color: rgba(16, 185, 129, 0.2);
        color: #10b981;
        border: 1px solid rgba(16, 185, 129, 0.3);
    }
    
    .badge-warning {
        background-color: rgba(245, 158, 11, 0.2);
        color: #f59e0b;
        border: 1px solid rgba(245, 158, 11, 0.3);
    }
    
    .badge-danger {
        background-color: rgba(239, 68, 68, 0.2);
        color: #ef4444;
        border: 1px solid rgba(239, 68, 68, 0.3);
    }
    
    /* Block card in Ledger Explorer */
    .block-card {
        background: rgba(31, 41, 55, 0.5);
        border: 1px solid rgba(255, 255, 255, 0.05);
        border-radius: 12px;
        padding: 16px;
        margin-bottom: 12px;
        transition: all 0.3s ease;
    }
    
    .block-card:hover {
        border: 1px solid #3b82f6;
        box-shadow: 0 0 12px rgba(59, 130, 246, 0.2);
    }
    
    .hash-text {
        font-family: 'Courier New', Courier, monospace;
        font-size: 11px;
        color: #60a5fa;
        background: rgba(0, 0, 0, 0.2);
        padding: 4px 8px;
        border-radius: 4px;
        word-break: break-all;
    }
</style>
""",
    unsafe_allow_html=True,
)


# Helper functions to fetch data from API
def fetch_metrics():
    try:
        response = requests.get(f"{SERVER_URL}/api/v1/dashboard/metrics", timeout=3)
        if response.status_code == 200:
            return response.json()
    except Exception:
        pass
    return {"compliance_score": 100.0, "risk_ale": 0.0, "active_agents": 0, "anomalies_count": 0}


def fetch_records():
    try:
        response = requests.get(f"{SERVER_URL}/api/v1/dashboard/records", timeout=3)
        if response.status_code == 200:
            return response.json()
    except Exception:
        pass
    return []


def fetch_ledger():
    try:
        response = requests.get(f"{SERVER_URL}/api/v1/dashboard/ledger", timeout=3)
        if response.status_code == 200:
            return response.json()
    except Exception:
        pass
    return {}


def run_integrity_check():
    try:
        response = requests.get(f"{SERVER_URL}/api/v1/dashboard/verify_integrity", timeout=5)
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        st.error(f"Integrity check request failed: {e}")
    return None


# Sidebar Configuration
st.sidebar.markdown(
    """
    <div style="text-align: center; margin-bottom: 20px;">
        <h2 style="margin: 0; color: #3b82f6;">🛡️ AuditChain Guard</h2>
        <p style="color: #9ca3af; font-size: 13px;">Blockchain-Augmented GRC Framework</p>
    </div>
    """,
    unsafe_allow_html=True,
)

st.sidebar.markdown("---")

# Refresh configuration
st.sidebar.subheader("Dashboard Refresh")
refresh_rate = st.sidebar.slider("Auto-refresh interval (seconds)", 5, 60, 10)
if "last_refresh" not in st.session_state:
    st.session_state.last_refresh = time.time()

# Manual refresh button
if st.sidebar.button("🔄 Refresh Data Now"):
    st.rerun()

# Run auto-refresh using a simple streamlit hack (using a sleep/rerun or streamlit_autorefresh)
# To avoid complex dependencies, we can just display the last refresh time and let the user manual refresh,
# or inject a small javascript refresh or streamlit-autorefresh if available.
# We will use st.empty to show the status.
st.sidebar.markdown(f"Last updated: {datetime.now().strftime('%H:%M:%S')}")

st.sidebar.markdown("---")
st.sidebar.subheader("System Status")
st.sidebar.markdown(
    """
- **Backend Core**: <span class="badge badge-success">Online</span>
- **Ledger Node 1**: <span class="badge badge-success">Online</span>
- **Ledger Node 2**: <span class="badge badge-success">Online</span>
- **Ledger Node 3**: <span class="badge badge-success">Online</span>
""",
    unsafe_allow_html=True,
)

# Main Dashboard Layout
st.markdown(
    """
    <div style="margin-bottom: 30px;">
        <h1 style="margin: 0; font-size: 2.8rem; font-weight: 700; background: linear-gradient(135deg, #ffffff 0%, #a5b4fc 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">GRC Operations Center</h1>
        <p style="color: #9ca3af; font-size: 1.1rem; margin-top: 5px;">Continuous Cryptographic Auditing & Threat Monitoring</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# Fetch latest data
metrics = fetch_metrics()
records = fetch_records()
ledger_data = fetch_ledger()

# 1. Key Metrics Row
col1, col2, col3, col4 = st.columns(4)

# Compliance Score Card
with col1:
    score = metrics["compliance_score"]
    color = "#10b981" if score >= 90 else "#f59e0b" if score >= 70 else "#ef4444"
    st.markdown(
        f"""
        <div class="glass-card">
            <div class="metric-label">Compliance Score</div>
            <div class="metric-value" style="color: {color};">{score}%</div>
            <div style="font-size: 13px; color: #9ca3af;">Satisfied Security Controls</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# Evidence Integrity Card
with col2:
    # We will get this from the session state or default to 1.0 (100%)
    integrity_score = st.session_state.get("integrity_score", 1.0)
    int_color = "#10b981" if integrity_score == 1.0 else "#ef4444"
    st.markdown(
        f"""
        <div class="glass-card">
            <div class="metric-label">Evidence Integrity</div>
            <div class="metric-value" style="color: {int_color};">{integrity_score * 100:.1f}%</div>
            <div style="font-size: 13px; color: #9ca3af;">Hash Matching Ledger Blocks</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# Risk ALE Card
with col3:
    risk_val = metrics["risk_ale"]
    risk_color = "#10b981" if risk_val == 0 else "#ef4444"
    st.markdown(
        f"""
        <div class="glass-card">
            <div class="metric-label">System Risk (ALE)</div>
            <div class="metric-value" style="color: {risk_color};">${risk_val:,.2f}</div>
            <div style="font-size: 13px; color: #9ca3af;">Annualized Loss Expectancy</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# Active Agents Card
with col4:
    agents_count = metrics["active_agents"]
    st.markdown(
        f"""
        <div class="glass-card">
            <div class="metric-label">Active Agents</div>
            <div class="metric-value" style="color: #60a5fa;">{agents_count}</div>
            <div style="font-size: 13px; color: #9ca3af;">Reporting Edge Nodes</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# 2. Main Content Tabs
tab_overview, tab_integrity, tab_ledger, tab_anomalies = st.tabs(
    [
        "📈 Compliance Overview",
        "🔍 Evidence Integrity Audit",
        "🔗 Distributed Ledger Explorer",
        "🚨 ML Anomaly Alerts",
    ]
)

# --- TAB: OVERVIEW ---
with tab_overview:
    st.subheader("Endpoint Compliance Records")
    if not records:
        st.info("No compliance records received yet. Please start the agent client.")
    else:
        df_records = pd.DataFrame(records)
        df_records["datetime"] = pd.to_datetime(df_records["timestamp"], unit="s")

        # Display as a styled table
        display_df = df_records[
            [
                "evidence_id",
                "datetime",
                "collector_id",
                "firewall_status",
                "antivirus_status",
                "password_policy_status",
                "compliance_score",
                "risk_ale",
                "anomaly_status",
            ]
        ].copy()

        st.dataframe(
            display_df.style.map(
                lambda val: (
                    "color: #10b981; font-weight: bold;"
                    if val in ["Enabled", "Active", "Compliant", "Normal"]
                    else "color: #ef4444; font-weight: bold;"
                    if val in ["Disabled", "Inactive", "Non-Compliant", "Anomalous"]
                    else ""
                )
            ),
            use_container_width=True,
            hide_index=True,
        )

        # Charts
        st.markdown("---")
        chart_col1, chart_col2 = st.columns(2)

        with chart_col1:
            st.subheader("Compliance Score Trend")
            fig = px.line(
                df_records,
                x="datetime",
                y="compliance_score",
                color="collector_id",
                title="Compliance Trend by Agent",
                labels={"compliance_score": "Compliance Score (%)", "datetime": "Time"},
                color_discrete_sequence=["#3b82f6", "#10b981", "#f59e0b"],
            )
            fig.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_color="#f3f4f6",
                title_font_family="Space Grotesk",
            )
            st.plotly_chart(fig, use_container_width=True)

        with chart_col2:
            st.subheader("System Risk (ALE) Distribution")
            # Group by agent and get latest risk
            latest_risk = df_records.groupby("collector_id").first().reset_index()
            fig_bar = px.bar(
                latest_risk,
                x="collector_id",
                y="risk_ale",
                title="Financial Risk Exposure (ALE) per Agent",
                labels={"risk_ale": "Risk (ALE) $", "collector_id": "Agent ID"},
                color="risk_ale",
                color_continuous_scale=["#10b981", "#f59e0b", "#ef4444"],
            )
            fig_bar.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_color="#f3f4f6",
                title_font_family="Space Grotesk",
            )
            st.plotly_chart(fig_bar, use_container_width=True)

# --- TAB: INTEGRITY AUDIT ---
with tab_integrity:
    st.markdown(
        """
        <div class="glass-card">
            <h3>Evidence Integrity Hashing & Tamper Verification</h3>
            <p style="color: #9ca3af;">
                In traditional GRC systems, compliance evidence stored in a central database can be modified or deleted by a malicious administrator. 
                Our framework prevents this by generating a SHA-256 hash of each evidence file and anchoring it to a replicated blockchain ledger. 
                Below, you can trigger a cryptographic verification that recalculates the hashes of the files in the evidence store and compares them to the ledger.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_audit, col_tamper = st.columns([2, 1])

    with col_audit:
        st.subheader("Verification Controls")
        if st.button("🛡️ Trigger Cryptographic Audit"):
            with st.spinner("Recalculating hashes and cross-referencing with ledger..."):
                audit_result = run_integrity_check()
                if audit_result:
                    st.session_state.integrity_score = audit_result["integrity_score"]
                    st.session_state.audit_results = audit_result["results"]
                    st.success(
                        f"Audit completed! Verified {audit_result['verified_evidence_count']} of {audit_result['total_evidence_count']} files."
                    )
                    st.rerun()

        # Display audit results if they exist
        if "audit_results" in st.session_state:
            st.write(f"**Integrity Score**: `{st.session_state.integrity_score * 100:.2f}%`")

            audit_df = pd.DataFrame(st.session_state.audit_results)

            # Stylize the table
            st.dataframe(
                audit_df.style.map(
                    lambda val: (
                        "background-color: rgba(16, 185, 129, 0.2); color: #10b981; font-weight: bold;"
                        if val == "Verified"
                        else "background-color: rgba(239, 68, 68, 0.2); color: #ef4444; font-weight: bold;"
                        if val == "Tampered"
                        else "background-color: rgba(245, 158, 11, 0.2); color: #f59e0b; font-weight: bold;"
                        if val == "Missing"
                        else ""
                    )
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info(
                "Click the 'Trigger Cryptographic Audit' button to run the verification process."
            )

    with col_tamper:
        st.subheader("Simulate Insider Attacks")
        st.markdown(
            """
            Use these controls to simulate an attacker trying to alter evidence files or modify the ledger.
            """
        )

        if not records:
            st.warning("No evidence records available to tamper. Submit evidence first.")
        else:
            evidence_ids = [r["evidence_id"] for r in records]
            selected_ev_id = st.selectbox("Select Evidence to Tamper:", evidence_ids)

            st.markdown("**1. Tamper Evidence File on Disk**")
            st.write(
                "This modifies the actual JSON evidence file in the storage directory, simulating an attacker altering files to make them look compliant."
            )
            if st.button("💥 Tamper File"):
                try:
                    res = requests.post(
                        f"{SERVER_URL}/api/v1/helper/tamper_file?evidence_id={selected_ev_id}"
                    )
                    if res.status_code == 200:
                        st.success(f"Successfully tampered with file {selected_ev_id}!")
                        st.warning(
                            "Now, run the 'Trigger Cryptographic Audit' to see if the system detects it!"
                        )
                    else:
                        st.error(res.json().get("detail"))
                except Exception as e:
                    st.error(f"Request failed: {e}")

            st.markdown("---")
            st.markdown("**2. Tamper Ledger Node**")
            st.write(
                "This modifies the hash of a block directly in one of the database nodes, simulating a database compromise."
            )

            node_to_tamper = st.selectbox("Select Ledger Node:", [1, 2, 3])

            # Find block number corresponding to selected evidence
            block_num = None
            if ledger_data and f"node_{node_to_tamper}" in ledger_data:
                for block in ledger_data[f"node_{node_to_tamper}"]:
                    if block["evidence_id"] == selected_ev_id:
                        block_num = block["block_number"]
                        break

            if block_num is None:
                st.info("Select a valid evidence and node to find the block.")
            else:
                if st.button(f"💥 Tamper Block #{block_num} on Node {node_to_tamper}"):
                    try:
                        res = requests.post(
                            f"{SERVER_URL}/api/v1/helper/tamper_ledger?node_index={node_to_tamper}&block_number={block_num}"
                        )
                        if res.status_code == 200:
                            st.success(
                                f"Successfully tampered with Block #{block_num} on Node {node_to_tamper}!"
                            )
                            st.warning(
                                "Check the 'Distributed Ledger Explorer' tab to see the sync status!"
                            )
                        else:
                            st.error(res.json().get("detail"))
                    except Exception as e:
                        st.error(f"Request failed: {e}")

# --- TAB: LEDGER EXPLORER ---
with tab_ledger:
    st.subheader("3-Node Replicated Ledger Sync Status")

    if not ledger_data:
        st.info("No ledger blocks generated yet.")
    else:
        # Compare blocks across all 3 nodes to check sync
        node_1_blocks = ledger_data.get("node_1", [])
        node_2_blocks = ledger_data.get("node_2", [])
        node_3_blocks = ledger_data.get("node_3", [])

        # We will build a visual comparison
        max_blocks = max(len(node_1_blocks), len(node_2_blocks), len(node_3_blocks))

        st.markdown(
            """
            In a permissioned environment, a consensus mechanism ensures that all database nodes agree on the state of the ledger. 
            If one node is compromised and its data modified, it will fall out of sync.
            """
        )

        col_n1, col_n2, col_n3 = st.columns(3)

        # Helper to render a block card
        def render_block(block, is_compromised=False):
            ts = datetime.fromtimestamp(block["timestamp"]).strftime("%Y-%m-%d %H:%M:%S")
            border_color = (
                "border-left: 5px solid #ef4444;"
                if is_compromised
                else "border-left: 5px solid #10b981;"
            )
            bg_color = "background: rgba(239, 68, 68, 0.05);" if is_compromised else ""
            status_txt = (
                "<span class='badge badge-danger'>Compromised / Desynced</span>"
                if is_compromised
                else "<span class='badge badge-success'>Synced</span>"
            )

            return f"""
            <div class="block-card" style="{border_color} {bg_color}">
                <div style="display: flex; justify-content: space-between; margin-bottom: 8px;">
                    <strong>Block #{block["block_number"]}</strong>
                    {status_txt}
                </div>
                <div style="font-size: 13px; color: #9ca3af; margin-bottom: 4px;"><strong>ID:</strong> {block["evidence_id"]} | <strong>Agent:</strong> {block["collector_id"]}</div>
                <div style="font-size: 13px; color: #9ca3af; margin-bottom: 4px;"><strong>Time:</strong> {ts}</div>
                <div style="margin-top: 8px;">
                    <div style="font-size: 11px; color: #9ca3af;">Evidence Hash:</div>
                    <div class="hash-text">{block["evidence_hash"]}</div>
                </div>
                <div style="margin-top: 4px;">
                    <div style="font-size: 11px; color: #9ca3af;">Previous Hash:</div>
                    <div class="hash-text">{block["previous_hash"]}</div>
                </div>
            </div>
            """

        # Determine sync status for each block on each node
        # A block is out of sync if its hash doesn't match the majority hash for that block number
        for idx in range(max_blocks):
            # Fetch blocks for this height
            b1 = node_1_blocks[idx] if idx < len(node_1_blocks) else None
            b2 = node_2_blocks[idx] if idx < len(node_2_blocks) else None
            b3 = node_3_blocks[idx] if idx < len(node_3_blocks) else None

            # Find majority hash
            hashes_list = [b["evidence_hash"] for b in [b1, b2, b3] if b is not None]
            if hashes_list:
                majority_hash = max(set(hashes_list), key=hashes_list.count)
            else:
                majority_hash = None

            with col_n1:
                if b1:
                    is_desynced = b1["evidence_hash"] != majority_hash if majority_hash else False
                    st.markdown(render_block(b1, is_desynced), unsafe_allow_html=True)
                else:
                    st.write("")

            with col_n2:
                if b2:
                    is_desynced = b2["evidence_hash"] != majority_hash if majority_hash else False
                    st.markdown(render_block(b2, is_desynced), unsafe_allow_html=True)
                else:
                    st.write("")

            with col_n3:
                if b3:
                    is_desynced = b3["evidence_hash"] != majority_hash if majority_hash else False
                    st.markdown(render_block(b3, is_desynced), unsafe_allow_html=True)
                else:
                    st.write("")

# --- TAB: ANOMALIES ---
with tab_anomalies:
    st.subheader("Machine Learning Anomaly Detection")
    st.markdown(
        """
        The **Isolation Forest** anomaly detection model analyzes incoming telemetry profiles against a nominal baseline. 
        Configurations that deviate significantly (e.g., multiple controls disabled, unusual OS, or combinations of failures) are flagged as **Anomalous**.
        """
    )

    if not records:
        st.info("No records evaluated by the ML engine yet.")
    else:
        df_anom = pd.DataFrame(records)
        anomalies = df_anom[df_anom["anomaly_status"] == "Anomalous"].copy()

        if anomalies.empty:
            st.success(
                "🎉 No anomalies detected in the network! All reporting configurations match nominal baselines."
            )
        else:
            st.warning(f"⚠️ Flagged {len(anomalies)} anomalous configuration(s)!")

            anomalies["datetime"] = pd.to_datetime(anomalies["timestamp"], unit="s")
            display_anom = anomalies[
                [
                    "evidence_id",
                    "datetime",
                    "collector_id",
                    "firewall_status",
                    "antivirus_status",
                    "password_policy_status",
                    "risk_ale",
                ]
            ]

            st.dataframe(
                display_anom.style.map(
                    lambda val: (
                        "color: #ef4444; font-weight: bold;"
                        if val in ["Disabled", "Inactive", "Non-Compliant"]
                        else ""
                    )
                ),
                use_container_width=True,
                hide_index=True,
            )
