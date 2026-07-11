"""Dicionarios e regras para analise de conteudo por IA (Fase 3)."""

CONTENT_TYPES = {
    "gameplay": ["gameplay", "gta", "minecraft", "fortnite", "jogo", "game", "xbox", "playstation", "steam"],
    "drone": ["drone", "aereo", "aerial", "flyover", "dji"],
    "pessoa": ["pessoa", "homem", "mulher", "rosto", "selfie", "vlog", "influencer"],
    "narrador": ["narrador", "narracao", "voiceover", "historia", "storytelling"],
    "entrevista": ["entrevista", "interview", "podcast", "conversa"],
    "documentario": ["documentario", "documentary", "reportagem", "fatos"],
    "natureza": ["natureza", "nature", "floresta", "montanha", "rio", "cachoeira"],
    "carro": ["carro", "car", "ferrari", "lamborghini", "bmw", "motor", "corrida"],
    "cidade": ["cidade", "city", "urbano", "rua", "avenida", "metro"],
    "praia": ["praia", "beach", "mar", "oceano", "sunset", "por do sol"],
}

EMOTIONS = {
    "energia": ["explosao", "acelerado", "intenso", "rapido", "adrenalina", "fire"],
    "calma": ["calmo", "relax", "peaceful", "suave", "lofi", "asmr"],
    "luxo": ["luxo", "luxury", "mansao", "milionario", "rich", "dubai", "ferrari"],
    "humor": ["engracado", "funny", "meme", "risada", "comedia"],
    "motivacao": ["motivacao", "mindset", "sucesso", "empreendedor", "grind", "hustle"],
    "tristeza": ["triste", "sad", "emocionante", "choro", "saudade"],
}

OBJECTS = {
    "pessoa": ["pessoa", "homem", "mulher", "people", "man", "woman", "rosto"],
    "carro": ["carro", "car", "veiculo", "ferrari", "bmw", "moto"],
    "dinheiro": ["dinheiro", "money", "cash", "bitcoin", "crypto", "dolar"],
    "computador": ["computador", "pc", "laptop", "teclado", "monitor", "coding"],
    "cidade": ["cidade", "predio", "skyline", "urban"],
    "praia": ["praia", "mar", "areia", "beach", "ocean"],
    "floresta": ["floresta", "arvore", "forest", "jungle"],
    "cachorro": ["cachorro", "dog", "pet", "cao"],
    "gato": ["gato", "cat", "kitten"],
    "arma": ["arma", "gun", "rifle", "tiro"],
    "celular": ["celular", "phone", "iphone", "smartphone"],
}

AUTO_TAG_KEYWORDS = {
    "luxo": ["luxo", "luxury", "mansao", "mansion"],
    "ferrari": ["ferrari", "lamborghini", "supercar"],
    "dubai": ["dubai", "emirates"],
    "milionario": ["milionario", "millionaire", "billionaire"],
    "empreendedorismo": ["empreendedor", "startup", "negocio", "business"],
    "bitcoin": ["bitcoin", "btc", "crypto", "ethereum"],
    "tecnologia": ["tech", "tecnologia", "ai", "software", "coding"],
    "gta": ["gta", "grand theft auto"],
    "explosao": ["explosao", "explosion", "bomb", "boom"],
    "perseguicao": ["perseguicao", "chase", "police", "fuga"],
}
