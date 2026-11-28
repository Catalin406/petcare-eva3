// ============================================================
// CONFIG.JS / DIRECCIÓN DE LA API
// Este es el ÚNICO lugar que hay que cambiar si la API cambia de dirección.
//  - Producción: la API Gateway de AWS (valor de abajo).
//  - Pruebas en tu computador: "http://127.0.0.1:8000/api" (con el servidor Django
//    encendido y CORS_ALLOWED_ORIGINS=http://localhost:5500 en su .env).
// ============================================================
const API_BASE = "https://g2abjxyyz9.execute-api.us-east-1.amazonaws.com/api";
