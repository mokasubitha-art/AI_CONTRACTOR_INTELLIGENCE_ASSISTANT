import os
import json
import math
import re
import string
import pdfplumber

def clean_text(text: str) -> str:
    """Clean extra spaces and basic formatting artifacts."""
    if not text:
        return ""
    # Normalize whitespaces
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def extract_and_chunk_pdf(pdf_path: str, chunk_size: int = 1000, overlap: int = 200) -> list:
    """
    Extracts text from a PDF file using pdfplumber and chunks it into
    overlapping segments of a given size.
    """
    full_text = ""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    full_text += page_text + "\n"
    except Exception as e:
        print(f"Error reading PDF {pdf_path}: {e}")
        return []
    
    full_text = clean_text(full_text)
    if not full_text:
        return []
    
    # Chunking logic
    chunks = []
    start = 0
    text_len = len(full_text)
    
    while start < text_len:
        end = min(start + chunk_size, text_len)
        chunk = full_text[start:end]
        chunks.append(chunk)
        if end == text_len:
            break
        start += (chunk_size - overlap)
        
    return chunks

def get_chunks_json_path(pdf_path: str) -> str:
    """Returns the path where the JSON file of text chunks is stored."""
    base, _ = os.path.splitext(pdf_path)
    return base + ".chunks.json"

def save_document_chunks(pdf_path: str, chunks: list):
    """Saves the document text chunks as a JSON file adjacent to the PDF."""
    json_path = get_chunks_json_path(pdf_path)
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(chunks, f, ensure_ascii=False, indent=2)

def load_document_chunks(pdf_path: str) -> list:
    """Loads document text chunks from its JSON file. If it doesn't exist, generates it."""
    json_path = get_chunks_json_path(pdf_path)
    if os.path.exists(json_path):
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    # Fallback to extraction
    chunks = extract_and_chunk_pdf(pdf_path)
    if chunks:
        save_document_chunks(pdf_path, chunks)
    return chunks

# --- Pure Python TF-IDF Ranker ---

def tokenize(text: str) -> list:
    """Tokenizes text into lowercased alphanumeric words, removing punctuation."""
    text = text.lower()
    text = re.sub(f'[{re.escape(string.punctuation)}]', ' ', text)
    return [word for word in text.split() if len(word) > 1]

class PurePythonRAG:
    """
    A lightweight, pure-Python search index using TF-IDF.
    Avoids C-compilation dependency issues of Faiss/ChromaDB on Windows.
    """
    def __init__(self, chunks: list):
        self.chunks = chunks
        self.num_docs = len(chunks)
        self.doc_tokens = [tokenize(chunk) for chunk in chunks]
        
        # Calculate Document Frequency (DF)
        self.df = {}
        for tokens in self.doc_tokens:
            for token in set(tokens):
                self.df[token] = self.df.get(token, 0) + 1

    def search(self, query_text: str, top_k: int = 5) -> list:
        """Ranks chunks based on cosine similarity of TF-IDF scores."""
        query_tokens = tokenize(query_text)
        if not query_tokens or self.num_docs == 0:
            return []

        scores = []
        for i, tokens in enumerate(self.doc_tokens):
            if not tokens:
                scores.append((0.0, i))
                continue

            # Calculate TF for query terms in this document
            token_counts = {}
            for t in tokens:
                token_counts[t] = token_counts.get(t, 0) + 1
            
            doc_len = len(tokens)
            score = 0.0
            for q_token in query_tokens:
                if q_token in token_counts:
                    tf = token_counts[q_token] / doc_len
                    # IDF with smoothing to avoid divide-by-zero
                    df_val = self.df.get(q_token, 0)
                    idf = math.log((self.num_docs + 1) / (df_val + 1)) + 1
                    score += tf * idf
            
            scores.append((score, i))

        # Sort documents by score descending
        scores.sort(key=lambda x: x[0], reverse=True)
        
        results = []
        for score, idx in scores[:top_k]:
            # Always return top matches, but filter out pure zeros if we have enough matches
            results.append({
                'chunk': self.chunks[idx],
                'score': score
            })
            
        return results
