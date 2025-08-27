# app_minimal.py - Basic version with just Flask and PyPDF2
from flask import Flask, render_template, request, jsonify
import os
from werkzeug.utils import secure_filename
import PyPDF2
import glob

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Global variable to store loaded PDF content
pdf_content = {}

def load_all_pdfs():
    """Load all PDFs from knowledge_base folder into memory"""
    global pdf_content
    
    knowledge_base_path = "knowledge_base"
    
    if not os.path.exists(knowledge_base_path):
        print("Error: knowledge_base folder not found!")
        return
    
    # Get all PDF files
    pdf_files = glob.glob(os.path.join(knowledge_base_path, "*.pdf"))
    
    if not pdf_files:
        print("Warning: No PDF files found in knowledge_base folder!")
        return
    
    print(f"Loading {len(pdf_files)} PDF files:")
    
    for pdf_path in sorted(pdf_files):
        filename = os.path.basename(pdf_path)
        print(f"Loading: {filename}")
        
        try:
            with open(pdf_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                text_content = ""
                
                for page_num, page in enumerate(pdf_reader.pages):
                    page_text = page.extract_text()
                    text_content += f"\n--- Page {page_num + 1} ---\n{page_text}"
                
                pdf_content[filename] = text_content
                print(f"  ✓ Loaded {len(pdf_reader.pages)} pages from {filename}")
                
        except Exception as e:
            print(f"  ✗ Error loading {filename}: {e}")
    
    print(f"Successfully loaded {len(pdf_content)} PDF files into memory")

def search_pdfs(query):
    """Simple text search through loaded PDFs"""
    query_lower = query.lower()
    results = []
    
    for filename, content in pdf_content.items():
        # Split content by pages
        pages = content.split("--- Page ")
        
        for page_section in pages[1:]:  # Skip first empty split
            if query_lower in page_section.lower():
                # Extract page number
                page_num = page_section.split(" ---")[0]
                # Extract relevant text (200 chars around the match)
                content_text = page_section.split("---")[1] if "---" in page_section else page_section
                
                # Find the position of the query and get context
                pos = content_text.lower().find(query_lower)
                if pos != -1:
                    start = max(0, pos - 100)
                    end = min(len(content_text), pos + 200)
                    context = content_text[start:end]
                    
                    results.append({
                        'filename': filename,
                        'page': page_num,
                        'context': context,
                        'relevance': content_text.lower().count(query_lower)
                    })
    
    # Sort by relevance (number of matches)
    results.sort(key=lambda x: x['relevance'], reverse=True)
    return results[:3]  # Return top 3 matches

def extract_text_from_pdf(pdf_file):
    """Extract text from uploaded PDF problem"""
    try:
        pdf_reader = PyPDF2.PdfReader(pdf_file)
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text()
        return text
    except Exception as e:
        return f"Error reading PDF: {e}"

@app.route('/')
def home():
    """Main interface for students"""
    return render_template('agent_interface.html')

@app.route('/ask', methods=['POST'])
def ask_question():
    """Handle student questions with simple text search"""
    try:
        question = request.form.get('question', '').strip()
        
        if not question:
            return jsonify({"error": "Please enter a question"})
        
        if not pdf_content:
            return jsonify({
                "error": "No course materials loaded. Please check that PDFs are in the knowledge_base folder."
            })
        
        # Search through PDFs
        search_results = search_pdfs(question)
        
        if not search_results:
            return jsonify({
                "answer": f"I couldn't find information about '{question}' in your course materials. Try using different keywords or check your textbook index.",
                "sources": []
            })
        
        # Create response from search results
        answer_parts = [f"Here's what I found about '{question}' in your course materials:\n"]
        sources = []
        
        for i, result in enumerate(search_results, 1):
            answer_parts.append(f"\n**{i}. From {result['filename']} (Page {result['page']}):**")
            answer_parts.append(f"...{result['context']}...")
            sources.append(f"{result['filename']} (Page {result['page']})")
        
        answer_parts.append(f"\n**Suggestions:**")
        answer_parts.append("1. Read the full sections referenced above for complete understanding")
        answer_parts.append("2. Look for related definitions and theorems in the same chapters")
        answer_parts.append("3. Try asking more specific questions about particular concepts")
        
        response = {
            "answer": "\n".join(answer_parts),
            "sources": sources
        }
        
        return jsonify(response)
        
    except Exception as e:
        return jsonify({"error": f"Error processing question: {e}"})

@app.route('/upload_problem', methods=['POST'])
def upload_problem():
    """Handle uploaded problem files"""
    try:
        if 'problem_file' not in request.files:
            return jsonify({"error": "No file uploaded"})
        
        file = request.files['problem_file']
        if file.filename == '':
            return jsonify({"error": "No file selected"})
        
        if file and file.filename.lower().endswith('.pdf'):
            # Extract text from the PDF
            problem_text = extract_text_from_pdf(file)
            
            if "Error reading PDF" in problem_text:
                return jsonify({"error": problem_text})
            
            # Basic problem analysis
            analysis = f"""
**PROBLEM ANALYSIS:**

**Extracted Problem Text:**
{problem_text[:1000]}{'...' if len(problem_text) > 1000 else ''}

**General Approach for Probability/Statistics Problems:**

1. **Identify Key Terms:** Look for words like "probability", "expectation", "variance", "distribution", "convergence", "estimator", etc.

2. **Determine Problem Type:**
   - Proof problems: Look for "show that", "prove", "demonstrate"
   - Calculation problems: Look for "find", "compute", "calculate"
   - Conceptual: Look for "explain", "describe", "compare"

3. **Reference Your Materials:**
   - Check relevant chapters in your Bierens textbook
   - Look through your lecture notes for similar examples
   - Search for key terms in your course materials

4. **Problem-Solving Steps:**
   - Start with definitions of key concepts
   - Identify what's given and what needs to be found/proven
   - Work step by step using appropriate theorems
   - Check your work and interpretation

**Need more specific help?** Try asking questions about the specific concepts mentioned in this problem.
            """
            
            return jsonify({
                "problem_text": problem_text[:500] + "..." if len(problem_text) > 500 else problem_text,
                "analysis": analysis
            })
        else:
            return jsonify({"error": "Please upload a PDF file"})
            
    except Exception as e:
        return jsonify({"error": f"Error processing file: {e}"})

@app.route('/lti', methods=['POST'])
def lti_launch():
    """Basic LTI launch point for Canvas integration"""
    return render_template('agent_interface.html')

if __name__ == '__main__':
    # Create necessary directories
    os.makedirs('uploads', exist_ok=True)
    os.makedirs('knowledge_base', exist_ok=True)
    
    print("Starting EconStat Assistant (Minimal Version)")
    print("=" * 50)
    
    # Load all PDFs into memory
    load_all_pdfs()
    
    if pdf_content:
        print(f"\nReady to help students with {len(pdf_content)} course materials!")
        print("Open your browser to: http://localhost:5000")
    else:
        print("\nWarning: No course materials loaded!")
        print("Add your PDFs to the knowledge_base/ folder and restart")
    
    print("=" * 50)
    
    # Run the app
    app.run(debug=True, port=5000)