import os
import datetime
import pytz
app = Flask(__name__)
# AQUI: Liberando geral para evitar erros de bloqueio
CORS(app, resources={r"/*": {"origins": "*"}})

# --- ROTA DE TESTE (NOVA) ---
# Se você abrir o link do Render no navegador, vai ver essa mensagem
@app.route('/', methods=['GET'])
def home():
    return "🤖 O Robô da DCN Eletrônicos está ONLINE! Use /chat ou /webhook para falar com ele.", 200

# --- CONFIGURAÇÃO ---
os.environ["GOOGLE_API_KEY"] = "AIzaSyAD-CzBQqtV0_SEj7JIKD0vz7XTf2Yc15c"  # 

UPLOAD_FOLDER = 'uploads'
DB_FOLDER = 'db_chroma'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# URL da imagem da etiqueta (Usei uma pública de exemplo, você pode trocar pela sua)
TV_LABEL_IMAGE = "https://i.imgur.com/Xw8X3yD.jpeg"

llm = ChatGoogleGenerativeAI(model="gemini-pro", temperature=0.3)
embeddings = GoogleGenerativeAIEmbeddings(model="models/embedding-001")

# --- FUNÇÕES AUXILIARES ---

def is_working_hours():
    """Verifica se está dentro do horário comercial (Seg-Sex, 08h às 18h)"""
    tz = pytz.timezone('America/Sao_Paulo')
    now = datetime.datetime.now(tz)
    
    # 0 = Segunda, 4 = Sexta, 5 = Sábado, 6 = Domingo
    if now.weekday() > 4: 
        return False # Fim de semana
        
    current_hour = now.hour
    if 8 <= current_hour < 18: # Horário: 08:00 as 17:59
        return True
    return False

def process_document(filepath):
    if filepath.endswith('.pdf'): loader = PyPDFLoader(filepath)
    else: loader = TextLoader(filepath)
    documents = loader.load()
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    texts = text_splitter.split_documents(documents)
    vectordb = Chroma.from_documents(documents=texts, embedding=embeddings, persist_directory=DB_FOLDER)
    vectordb.persist()

# --- ROTAS ---

@app.route('/webhook', methods=['POST'])
def whatsapp_webhook():
    data = request.json
    print("📩 Recebido:", data)
    
    # Tenta extrair a mensagem (adapte conforme sua API de WhatsApp)
    user_msg = (data.get('message') or data.get('text') or "").strip()
    sender = data.get('phone') or "Cliente"

    if not user_msg:
        return jsonify({"status": "ignored"}), 200

    # 1. VERIFICAÇÃO DE HORÁRIO (Ausência)
    if not is_working_hours():
        return jsonify({
            "response": "Olá! Você entrou em contato com a DCN Eletrônicos fora do nosso horário comercial. Nosso atendimento é de Segunda a Sexta, das 08h às 18h. Deixe sua dúvida e o modelo da sua TV que seremos os primeiros a te responder amanhã cedo! 🌙"
        })

    # 2. MENU INICIAL (Se a pessoa disser "oi", "ola", "bom dia")
    saudacoes = ["oi", "olá", "ola", "bom dia", "boa tarde", "começar", "menu"]
    if user_msg.lower() in saudacoes:
        menu_text = (
            "Olá! Bem-vindo(a) à DCN Eletrônicos. 📺🛠️\n\n"
            "É um prazer atender você! Para que possamos te ajudar com mais agilidade, escolha uma das opções abaixo digitando o número correspondente:\n\n"
            "1️⃣ - Solicitar orçamento de conserto.\n"
            "2️⃣ - Saber o status de um aparelho.\n"
            "3️⃣ - Informações sobre retirada/entrega.\n"
            "4️⃣ - Falar com um atendente.\n\n"
            "💡 *Dica:* Se você precisa de um orçamento, já pode adiantar a marca e o modelo da sua TV (veja na foto abaixo onde encontrar) e nos contar qual o defeito!"
        )
        return jsonify({
            "response": menu_text,
            "media_url": TV_LABEL_IMAGE  # O Frontend/API deve enviar essa foto
        })

    # 3. LÓGICA DO MENU (Respostas rápidas sem gastar IA)
    if user_msg == "1":
        return jsonify({"response": "Perfeito! Para o orçamento, por favor envie:\n- Foto da etiqueta traseira (Modelo)\n- Um vídeo curto ou foto do defeito na tela.\n\nAssim que enviar, nossa IA ou técnico analisará!"})
    
    elif user_msg == "2":
        return jsonify({"response": "Para verificar o status, por favor digite o número da sua Ordem de Serviço (OS) ou o CPF cadastrado."})
    
    elif user_msg == "3":
        # Aqui a IA pode ajudar se você tiver um PDF com taxas de entrega,
        # mas podemos deixar uma resposta padrão:
        return jsonify({"response": "Realizamos retirada e entrega em domicílio! A taxa varia conforme o bairro. Por favor, informe seu endereço e bairro para calcularmos."})
    
    elif user_msg == "4":
        return jsonify({"response": "Entendido. Um de nossos atendentes humanos irá assumir a conversa em instantes. Por favor, aguarde."})

    # 4. INTELIGÊNCIA ARTIFICIAL (Para todo o resto)
    # Se não for menu nem saudação, a IA lê os PDFs e responde.
    try:
        vectordb = Chroma(persist_directory=DB_FOLDER, embedding_function=embeddings)
        qa_chain = RetrievalQA.from_chain_type(llm=llm, chain_type="stuff", retriever=vectordb.as_retriever())
        ai_response = qa_chain.run(user_msg)
        return jsonify({"response": ai_response})
    except:
        return jsonify({"response": "Ainda não tenho informações suficientes nos manuais para responder isso, mas anotei seu pedido!"})

# Mantém as rotas de upload e chat que já existiam
@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files: return jsonify({"error": "Erro"}), 400
    file = request.files['file']
    filename = secure_filename(file.filename)
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    file.save(filepath)
    process_document(filepath)
    return jsonify({"message": "OK"}), 200

@app.route('/chat', methods=['POST']) # Rota para testar no site
def chat():
    # Redireciona para a mesma lógica do webhook para testar igual
    return whatsapp_webhook() 

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)