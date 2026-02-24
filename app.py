import streamlit as st
import google.generativeai as genai
import pandas as pd
import yfinance as yf
import pdfplumber
import os
from dotenv import load_dotenv
import plotly.graph_objects as go
from datetime import datetime
import requests
import io

# Load environment variables
load_dotenv()

# Page configuration
st.set_page_config(
    page_title="Balance Sheet Analyzer AI",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for premium look
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }
    
    .main {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        color: #f8fafc;
    }
    
    .stButton>button {
        background: linear-gradient(90deg, #3b82f6 0%, #2563eb 100%);
        color: white;
        border-radius: 8px;
        border: none;
        padding: 0.5rem 2rem;
        font-weight: 600;
        transition: all 0.3s ease;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
    }
    
    .stButton>button:hover {
        transform: translateY(-2px);
        box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05);
        background: linear-gradient(90deg, #60a5fa 0%, #3b82f6 100%);
    }
    
    .card {
        background: rgba(30, 41, 59, 0.7);
        backdrop-filter: blur(12px);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 16px;
        padding: 24px;
        margin-bottom: 20px;
    }
    
    .sidebar .sidebar-content {
        background: #0f172a;
    }
    
    h1, h2, h3 {
        color: #f8fafc !important;
        font-weight: 700 !important;
    }
    
    .stChatMessage {
        background: rgba(51, 65, 85, 0.4) !important;
        border-radius: 12px !important;
        margin-bottom: 10px !important;
    }
    
    .stTextInput>div>div>input {
        background: rgba(30, 41, 59, 0.5) !important;
        color: white !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
    }
    
    .stock-up { color: #22c55e; }
    .stock-down { color: #ef4444; }
</style>
""", unsafe_allow_html=True)

# Helper functions for data extraction
def extract_text_from_pdf(pdf_file):
    with pdfplumber.open(pdf_file) as pdf:
        text = ""
        for page in pdf.pages:
            content = page.extract_text()
            if content:
                text += content + "\n"
    return text

def extract_text_from_excel(excel_file):
    df_dict = pd.read_excel(excel_file, sheet_name=None)
    combined_text = ""
    for sheet_name, df in df_dict.items():
        combined_text += f"Sheet: {sheet_name}\n"
        combined_text += df.to_string(index=False) + "\n\n"
    return combined_text

# Gemini integration
def get_gemini_response(api_key, context, prompt, history=[]):
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-2.5-flash')
    
    # Prepend context to the first message if history is empty
    if not history:
        full_prompt = f"Context from Balance Sheet:\n{context}\n\nQuestion: {prompt}"
    else:
        full_prompt = prompt
        
    chat = model.start_chat(history=history)
    response = chat.send_message(full_prompt)
    return response.text, chat.history

def analyze_balance_sheet(api_key, context):
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-2.5-flash')
    
    prompt = """
    You are a professional financial analyst. Analyze the following balance sheet data and provide a comprehensive report.
    Focus on:
    1. Key Financial Ratios (Current Ratio, Debt-to-Equity, ROE, etc.)
    2. Strength and Weaknesses.
    3. Year-over-year trends if data is available.
    4. Potential Red Flags.
    5. Company Name and Industry.
    
    Format the output in a professional Markdown structure with clear headings and bullet points.
    
    Also, identify the probable NSE/BSE ticker symbol for this company (e.g., RELIANCE.NS, TCS.NS). 
    Provide ONLY the ticker symbol at the very end of your response in a separate line starting with 'TICKER: '.
    """
    
    response = model.generate_content([prompt, context])
    return response.text

# Sidebar for configuration
with st.sidebar:
    st.title("⚙️ Configuration")
    api_key = st.text_input("Enter Gemini API Key", type="password", value=os.getenv("GOOGLE_API_KEY", ""))
    
    if not api_key:
        st.warning("Please enter your Gemini API Key to proceed.")
    else:
        st.success("API Key is ready!")
        
    st.divider()
    st.markdown("""
    ### About
    This AI-powered tool analyzes balance sheets (PDF/Excel) using **Gemini 2.5 Flash**. 
    It provides:
    - Detailed Financial Analysis
    - Stock Price Justification (Indian Stocks)
    - Interactive Chat with your Data
    """)

# Main UI
st.title("📊 Balance Sheet AI Analyzer")
st.markdown("---")

# File upload or Link section
with st.container():
    st.markdown("### 📥 Source Data")
    upload_tab, link_tab = st.tabs(["📤 Upload File", "🔗 Paste Link"])
    
    source_file = None
    
    with upload_tab:
        uploaded_file = st.file_uploader("Upload Balance Sheet (PDF or Excel)", type=["pdf", "xlsx", "xls"])
        if uploaded_file:
            source_file = uploaded_file
            
    with link_tab:
        file_url = st.text_input("Enter Balance Sheet Link (PDF/Excel)", placeholder="https://example.com/report.pdf")
        if file_url:
            if st.button("Fetch and Analyze"):
                try:
                    with st.spinner("Downloading file..."):
                        response = requests.get(file_url)
                        response.raise_for_status()
                        # Use Name for logic later, so create a wrapper object
                        class FileWrapper:
                            def __init__(self, content, name):
                                self.content = content
                                self.name = name
                            def read(self): return self.content
                            def getvalue(self): return self.content # For pdfplumber/pandas consistency
                        
                        # Determine file name from URL if possible
                        filename = file_url.split("/")[-1].split("?")[0]
                        if not any(filename.endswith(ext) for ext in [".pdf", ".xlsx", ".xls"]):
                            # Try from headers
                            content_type = response.headers.get('Content-Type', '').lower()
                            if 'pdf' in content_type: filename += ".pdf"
                            elif 'excel' in content_type or 'spreadsheet' in content_type: filename += ".xlsx"
                        
                        source_file = io.BytesIO(response.content)
                        source_file.name = filename
                        st.session_state.link_file = source_file
                except Exception as e:
                    st.error(f"Error downloading file: {e}")
            
            if "link_file" in st.session_state:
                source_file = st.session_state.link_file
                st.info(f"Using file: {source_file.name}")

if source_file and api_key:
    # Process file
    with st.spinner("Processing file..."):
        try:
            if source_file.name.endswith(".pdf"):
                content = extract_text_from_pdf(source_file)
            else:
                content = extract_text_from_excel(source_file)
        except Exception as e:
            st.error(f"Error reading file: {e}")
            content = None

    if content:
        # Session state for persistence
        if "analysis_report" not in st.session_state or st.session_state.get("last_uploaded") != source_file.name:
            with st.spinner("Analyzing with Gemini AI..."):
                report = analyze_balance_sheet(api_key, content)
                st.session_state.analysis_report = report
                st.session_state.last_uploaded = source_file.name
                
                # Extract ticker
                if "TICKER:" in report:
                    ticker = report.split("TICKER:")[1].strip()
                    st.session_state.ticker = ticker
                else:
                    st.session_state.ticker = None

    # Tabs for different features
    tab1, tab2, tab3 = st.tabs(["📑 Report", "💹 Stock Valuation", "💬 Chat with AI"])
    
    with tab1:
        st.markdown(st.session_state.analysis_report.split("TICKER:")[0])
        
    with tab2:
        if st.session_state.get("ticker"):
            st.subheader(f"Equity Analysis: {st.session_state.ticker}")
            try:
                stock = yf.Ticker(st.session_state.ticker)
                hist = stock.history(period="1mo")
                info = stock.info
                
                col1, col2, col3 = st.columns(3)
                curr_price = info.get('currentPrice', info.get('regularMarketPrice', 0))
                prev_close = info.get('previousClose', 0)
                change = curr_price - prev_close
                change_pct = (change / prev_close * 100) if prev_close else 0
                
                with col1:
                    st.metric("Current Price", f"₹{curr_price:,.2f}", f"{change_pct:+.2f}%")
                with col2:
                    st.metric("Market Cap", f"₹{info.get('marketCap', 0)/1e7:,.2f} Cr")
                with col3:
                    st.metric("P/E Ratio", f"{info.get('forwardPE', 'N/A')}")
                
                # Plot price chart
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=hist.index, y=hist['Close'], mode='lines', name='Price', line=dict(color='#3b82f6', width=3)))
                fig.update_layout(
                    title="Price Action (Last 30 Days)",
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)',
                    font=dict(color='white'),
                    xaxis=dict(showgrid=False),
                    yaxis=dict(showgrid=True, gridcolor='rgba(255,255,255,0.1)')
                )
                st.plotly_chart(fig, use_container_width=True)
                
                # Valuation Justification
                st.markdown("### 🤖 AI Valuation Justification")
                val_prompt = f"""
                Based on the previous analysis of the balance sheet and the following market data for {st.session_state.ticker}:
                Current Price: ₹{curr_price}
                Market Cap: ₹{info.get('marketCap')}
                P/E Ratio: {info.get('trailingPE')}
                52 Week High: ₹{info.get('fiftyTwoWeekHigh')}
                52 Week Low: ₹{info.get('fiftyTwoWeekLow')}
                
                Does the current stock price seem justified based on the company's financial health discovered in the balance sheet? 
                Explain why or why not in detail.
                """
                
                if "valuation_report" not in st.session_state:
                    with st.spinner("Generating valuation perspective..."):
                        val_response, _ = get_gemini_response(api_key, content, val_prompt)
                        st.session_state.valuation_report = val_response
                
                st.markdown(st.session_state.valuation_report)
                
            except Exception as e:
                st.error(f"Could not fetch stock data for {st.session_state.ticker}. Error: {e}")
        else:
            st.info("No ticker identified. Please ensure the balance sheet contains the company name.")
            
    with tab3:
        st.subheader("Interactive Analysis Chat")
        
        if "chat_history" not in st.session_state:
            st.session_state.chat_history = []
            
        # Display chat messages
        for message in st.session_state.chat_history:
            role = "user" if message.role == "user" else "assistant"
            with st.chat_message(role):
                st.markdown(message.parts[0].text)
                
        # Chat input
        if prompt := st.chat_input("Ask about the financial data..."):
            with st.chat_message("user"):
                st.markdown(prompt)
                
            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    response_text, new_history = get_gemini_response(
                        api_key, 
                        content, 
                        prompt, 
                        st.session_state.chat_history
                    )
                    st.markdown(response_text)
                    st.session_state.chat_history = new_history

else:
    st.info("👆 Upload a balance sheet and provide an API key to start the analysis.")

# Footer
st.markdown("---")
st.markdown(
    '<p style="text-align: center; color: #94a3b8;">Built with ❤️ using Gemini 2.5 Flash & Streamlit</p>', 
    unsafe_allow_html=True
)
