import os
import json
import uuid
from groq import Groq
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_bcrypt import Bcrypt
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
# Import database and pdf processing helpers
from database import (
    init_db, get_user_by_id, get_user_by_username, get_user_by_email,
    create_user, update_user_api_key, update_user_password,
    add_document, get_documents_by_user, get_document_by_id, delete_document,
    add_chat_message, get_chat_history, clear_chat_history
)
from pdf_processor import load_document_chunks, PurePythonRAG

# Load environment variables
load_dotenv()

app = Flask(__name__)

# Security configurations
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', os.urandom(32).hex())
app.config['MAX_CONTENT_LENGTH'] = 25 * 1024 * 1024  # 25MB Max Upload Size
UPLOAD_FOLDER = os.path.join(app.instance_path, 'uploads')
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Ensure upload directory exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Initialize Flask Plugins
bcrypt = Bcrypt(app)
login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.login_message_category = 'error'
login_manager.init_app(app)

# Initialize DB tables on startup
init_db()

@login_manager.user_loader
def load_user(user_id):
    return get_user_by_id(int(user_id))

# Helper to parse encrypted API configurations
def get_user_api_config(user):
    """
    Parses user API key stored in JSON.
    Returns: (provider, api_key)
    """
    decrypted = user.decrypted_api_key
    if not decrypted:
        return 'openai', ""
    try:
        data = json.loads(decrypted)
        return data.get('api_provider', 'openai'), data.get('api_key', '')
    except json.JSONDecodeError:
        # Fallback if it was stored as a raw key in DB
        return 'openai', decrypted

# --- HTTP Web Routes ---

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        
        user = get_user_by_username(username)
        if user and bcrypt.check_password_hash(user.password_hash, password):
            login_user(user)
            flash('Logged in successfully.', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password.', 'error')
            
    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()
        
        if len(username) < 3:
            flash('Username must be at least 3 characters.', 'error')
        elif '@' not in email:
            flash('Invalid email address.', 'error')
        elif password != confirm_password:
            flash('Passwords do not match.', 'error')
        elif len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
        else:
            # Check duplicates
            if get_user_by_username(username):
                flash('Username is already taken.', 'error')
            elif get_user_by_email(email):
                flash('Email is already registered.', 'error')
            else:
                pw_hash = bcrypt.generate_password_hash(password).decode('utf-8')
                user_id = create_user(username, email, pw_hash)
                if user_id:
                    flash('Account created! Please sign in.', 'success')
                    return redirect(url_for('login'))
                else:
                    flash('Registration failed. Try again.', 'error')
                    
    return render_template('signup.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

# --- API Endpoints ---

@app.route('/api/documents', methods=['GET'])
@login_required
def api_documents():
    docs = get_documents_by_user(current_user.id)
    return jsonify(docs)

@app.route('/api/upload', methods=['POST'])
@login_required
def api_upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file segment found'}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
        
    if file and file.filename.lower().endswith('.pdf'):
        # Generate clean filename with UUID prefix to prevent collisions
        safe_name = secure_filename(file.filename)
        unique_name = f"{uuid.uuid4().hex}_{safe_name}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
        
        # Save file to disk
        file.save(file_path)
        
        # Register file in DB
        doc_id = add_document(current_user.id, safe_name, file_path)
        
        # Process and cache chunks instantly
        # (This avoids loading delay during chat interaction later)
        chunks = load_document_chunks(file_path)
        
        if not chunks:
            # Cleanup if empty/unparsable PDF
            delete_document(doc_id, current_user.id)
            return jsonify({'error': 'PDF text extraction yielded no content. Please upload a machine-readable document.'}), 400
            
        return jsonify({
            'message': 'File uploaded and processed',
            'doc_id': doc_id,
            'filename': safe_name
        })
        
    return jsonify({'error': 'Unsupported file type. Only PDFs are allowed.'}), 400

@app.route('/api/document/<int:doc_id>', methods=['DELETE'])
@login_required
def api_delete_document(doc_id):
    success = delete_document(doc_id, current_user.id)
    if success:
        return jsonify({'message': 'Document deleted successfully'})
    return jsonify({'error': 'Document not found or unauthorized'}), 404

@app.route('/api/chat/history', methods=['GET'])
@login_required
def api_chat_history():
    doc_id_arg = request.args.get('doc_id')
    doc_id = int(doc_id_arg) if doc_id_arg else None
    
    if doc_id:
        # Validate ownership
        doc = get_document_by_id(doc_id)
        if not doc or doc['user_id'] != current_user.id:
            return jsonify({'error': 'Unauthorized'}), 403
            
    history = get_chat_history(current_user.id, doc_id)
    return jsonify(history)

@app.route('/api/chat/clear', methods=['POST'])
@login_required
def api_clear_chat():
    doc_id_arg = request.args.get('doc_id')
    doc_id = int(doc_id_arg) if doc_id_arg else None
    
    if doc_id:
        doc = get_document_by_id(doc_id)
        if not doc or doc['user_id'] != current_user.id:
            return jsonify({'error': 'Unauthorized'}), 403
            
    clear_chat_history(current_user.id, doc_id)
    return jsonify({'message': 'Chat history cleared'})

@app.route('/api/chat', methods=['POST'])
@login_required
def api_chat():
    data = request.json or {}
    doc_id = data.get('doc_id')
    query = data.get('query', '').strip()
    
    if not doc_id or not query:
        return jsonify({'error': 'Missing doc_id or query'}), 400
        
    # Verify ownership
    doc = get_document_by_id(doc_id)
    if not doc or doc['user_id'] != current_user.id:
        return jsonify({'error': 'Document not found or access denied'}), 404
        
    # Always use the server environment variable for OpenAI credentials.
    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key:
        return jsonify({
            "error": "Groq API key not configured."
        }), 400
    # Load text chunks
    chunks = load_document_chunks(doc['file_path'])
    if not chunks:
        return jsonify({'error': 'Could not read document contents.'}), 500
        
    # Local RAG TF-IDF search
    rag = PurePythonRAG(chunks)
    search_results = rag.search(query, top_k=5)
    
    # Construct Context Prompt
    context_text = "\n\n---\n\n".join([item['chunk'] for item in search_results])
    
    system_instruction = (
        "You are an AI Contractor Intelligence Assistant specializing in construction and contractual documents. "
        "Your task is to answer queries using the provided document context. Support answers with specific numbers, "
        "milestones, values, and clauses from the context when available. If the answer cannot be found in the context, "
        "explain that clearly based on the provided text. Format your answer with clean Markdown, tables, and bold highlights."
    )
    
    prompt = f"""{system_instruction}

DOCUMENT FILENAME: {doc['filename']}

CONTEXT:
{context_text}

USER QUERY: {query}

ASSISTANT RESPONSE:"""

    from groq import Groq

    ai_response = ""

    try:
        client = Groq(api_key=api_key)

        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": system_instruction
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.2,
            max_tokens=2048
        )

        ai_response = response.choices[0].message.content

    except openai.error.RateLimitError as e:
        return jsonify({'error': 'OpenAI rate limit or quota exceeded. Please wait and try again later.'}), 429
    except openai.error.APIError as e:
        return jsonify({'error': f'OpenAI API error: {str(e)}'}), 502
    except openai.error.OpenAIError as e:
        return jsonify({'error': f'OpenAI error: {str(e)}'}), 502
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

    # Save to Chat history in database
    add_chat_message(current_user.id, doc_id, query, ai_response)
    
    return jsonify({
        'query': query,
        'ai_response': ai_response
    })

@app.route('/api/settings', methods=['GET'])
@login_required
def api_settings():
    # The app uses the server environment key for OpenAI.
    api_key = os.getenv('OPENAI_API_KEY', '')
    return jsonify({
        'api_provider': 'openai',
        'has_api_key': len(api_key) > 0
    })

@app.route('/api/change-password', methods=['POST'])
@login_required
def api_change_password():
    data = request.json or {}
    old_password = data.get('old_password', '').strip()
    new_password = data.get('new_password', '').strip()
    
    if not old_password or not new_password:
        return jsonify({'error': 'Missing fields'}), 400
        
    if not bcrypt.check_password_hash(current_user.password_hash, old_password):
        return jsonify({'error': 'Incorrect current password'}), 400
        
    if len(new_password) < 6:
        return jsonify({'error': 'New password must be at least 6 characters'}), 400
        
    new_hash = bcrypt.generate_password_hash(new_password).decode('utf-8')
    update_user_password(current_user.id, new_hash)
    
    return jsonify({'message': 'Password updated successfully'})

# Run server
if __name__ == '__main__':
    # Default Flask port
    app.run(host='127.0.0.1', port=5000, debug=True)
