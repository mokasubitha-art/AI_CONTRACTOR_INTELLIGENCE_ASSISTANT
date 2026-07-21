# AI Contractor Intelligence Assistant

The **AI Contractor Intelligence Assistant** is a production-ready, full-stack web application designed for construction planners, developers, and project managers to easily parse, analyze, and query contractor documents such as Tenders, Contracts, Invoices, and Bills of Quantities (BOQs).

Built using **Python (Flask)**, **SQLite**, and **Tailwind CSS**, it features a robust, C-compilation-free local RAG indexing pipeline and OpenAI-only API integration.

## Key Features

1. **Secure Session Authentication**: Dual-state Login & Signup forms with bcrypt hashing and session protection.
2. **Encrypted Credentials**: Stored user API keys are encrypted at rest using Fernet symmetric encryption linked to a persistent local key.
3. **Interactive Workspace**:
   - **Collapsible Sidebar**: Lists your uploaded documents, features instant PDF drop-zones, and houses user credentials control.
   - **Modern Theme Toggle**: Real-time Light & Dark mode toggle with persistent state synchronization.
   - **Quick Action Prompts**: One-click actions to instantly "Summarize Tenders", "Extract BOQ Costs", or "Identify Risks".
4. **Lightweight Local RAG Engine**: Pure-Python TF-IDF chunk indexing and ranking that avoids heavy C++ native compilation issues (e.g., ChromaDB, Faiss) on Windows.
5. **Rich Chat UI**:
   - Real-time streaming-like Fetch API interactions.
   - Rendered Markdown styling including tables, header hierarchy, bulleted lists, and code blocks.
   - **Copy & Export**: Instant clipboard copy and export to formatted PDF files.

---

## Technology Stack

- **Backend**: Python 3.8+, Flask, Flask-Login, Flask-Bcrypt, cryptography, python-dotenv
- **PDF & RAG**: pdfplumber, local TF-IDF (math, re, json)
- **Frontend**: Tailwind CSS v3, FontAwesome 6, Google Font (Inter & Outfit), Marked.js, jsPDF

---

## Directory Structure

```text
AI/
├── app.py                  # Main Flask routes, sessions & AI handlers
├── database.py             # Database SQLite helpers & cryptographic Fernet wrapper
├── pdf_processor.py        # PDF parser, chunking, and TF-IDF matcher
├── requirements.txt        # Package dependencies
├── secret.key              # Cryptographic key (auto-generated on first boot)
├── database.db             # SQLite Database (auto-generated on first boot)
├── README.md               # Setup and instruction manual
├── static/
│   ├── app.js              # State logic, API fetch calls, drag-drop & formatting
│   └── style.css           # Custom theme adjustments, animations & markdown support
├── templates/
│   ├── base.html           # Main layout scaffold & theme scripts
│   ├── login.html          # Registration login page
│   ├── signup.html         # User sign up form
│   └── dashboard.html      # Central workspace workspace
└── instance/
    └── uploads/            # Encoded contractor PDFs directory (auto-created)
```

---

## Quickstart Guide

### 1. Prerequisites
Ensure you have **Python 3.8+** installed on your system.

### 2. Clone/Copy Code base
Place all application files inside a workspace directory of your choice, e.g., `C:\Users\sahit\OneDrive\Desktop\AI`.

### 3. Setup Virtual Environment & Install Dependencies
Open your terminal (PowerShell or Command Prompt) and run:

```bash
# Navigate to the workspace directory
cd C:\Users\sahit\OneDrive\Desktop\AI

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install required packages
pip install -r requirements.txt
```

### 4. Configure Environment Variables
Create a `.env` file in the root directory:

```env
SECRET_KEY=some_random_hex_string_for_sessions
OPENAI_API_KEY=your_default_openai_api_key
```

The application uses the server environment variable only. No user API key input is required in the dashboard.

### 5. Launch the Server
Start the Flask development server:

```bash
python app.py
```

The application will initialize the SQLite schema and start running locally:
👉 **http://127.0.0.1:5000**

---

## Usage Guide

1. **Sign Up**: Create a new account at `http://127.0.0.1:5000/signup`.
2. **Configure API Credentials**:
   - Set your OpenAI key in the server `.env` file or environment variable as `OPENAI_API_KEY`.
   - There is no dashboard API key form; the app reads the environment value directly.
3. **Upload PDF**:
   - Drag a contractor PDF document (e.g., invoice, tender proposal) onto the dashed drop-zone in the sidebar, or click it to browse.
   - The document will be uploaded, parsed, chunked, and saved.
4. **Analyze & Chat**:
   - Click the uploaded document name in the sidebar.
   - Use the **Quick Actions** in the sidebar to run pre-designed complex prompts (e.g., "Extract BOQ / Costs").
   - Type custom questions into the chat input bar (e.g., *"Show me details of the payment schedules in section 4"*).
5. **Export Output**:
   - Hover or click the action bar underneath any AI response block to **Copy response** or **Export PDF**.
