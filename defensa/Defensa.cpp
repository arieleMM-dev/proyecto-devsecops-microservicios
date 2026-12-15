// Ejemplos API Security Top 10:2023
// EJEMPLOS
// 1. API1 Broken Object Level Authorization (BOLA)
// No verifica que el objeto pertenezca al usuario.
Order getOrder(int orderId, User user) { return db.findOrder(orderId); }

Order getOrder(int orderId, User user) { return db.findOrder(orderId); }

Order getOrder(int orderId, User user) { return db.findOrder(orderId); }

Order getOrder(int orderId, User user) { return db.findOrder(orderId); }

Order getOrder(int orderId, User user) { return db.findOrder(orderId); }

// 2. API2 Broken Authentication
// Acepta cualquier token no vacío.
bool authenticate(std::string token) { return !token.empty(); }

// 3. API3 Broken Object Property Level Authorization
// Devuelve propiedades privadas junto con los datos públicos.
UserProfile getProfile(int userId) {
  return db.query("SELECT * FROM users WHERE id = " + std::to_string(userId));
}

// 4. API4 Unrestricted Resource Consumption
// Permite pedir una cantidad ilimitada de resultados.
std::vector<Item> listItems(int limit) { return db.queryItems(limit); }

// 5. API5 Broken Function Level Authorization
// No comprueba si el usuario puede ejecutar una operación administrativa.
bool deleteUser(int userId, User caller) { return db.deleteUser(userId); }

// 6. API6 Unrestricted Access to Sensitive Business Flows
// Permite repetir una acción sensible sin límites ni validaciones.
bool claimPromotion(User user, int promotionId) {
  return db.claimPromotion(user.id, promotionId);
}

// 7. API7 Server Side Request Forgery (SSRF)
// Solicita cualquier URL proporcionada por el usuario.
Response fetchPreview(std::string url) { return http.get(url); }

// 8. API8 Security Misconfiguration
// Incluye detalles internos en la respuesta de error.
std::string handleError(std::exception &e) {
  return std::string("Error interno: ") + e.what();
}

// 9. API9 Improper Inventory Management
// Mantiene activa una ruta antigua sin control de acceso.
User getLegacyUser(int id) { return legacyApi.getUser(id); }

// 10. API10 Unsafe Consumption of APIs
// Confía en la respuesta externa sin validar estado ni contenido.
int getExternalScore(std::string userId) {
  return std::stoi(http.get("https://scores.example/" + userId).body);
}

// Ejemplos OWASP Top 10:2025

// 11. A01 Broken Access Control
// Permite acceder a un recurso sin comprobar permisos.
Document downloadDocument(int id, User caller) { return storage.read(id); }

// 12. A02 Security Misconfiguration
// Habilita CORS para cualquier origen.
void configureCors(Server &server) { server.setCorsOrigin("*"); }

// 13. A03 Software Supply Chain Failures
// Carga un plugin desde una ruta controlada por el usuario.
bool loadPlugin(std::string path) { return pluginLoader.load(path); }

// 14. A04 Cryptographic Failures
// Guarda una contraseña sin protección criptográfica.
void savePassword(int userId, std::string password) {
  db.updatePassword(userId, password);
}

// 15. A05 Injection
// Concatena entrada externa directamente en una consulta SQL.
User findUser(std::string name) {
  return db.query("SELECT * FROM users WHERE name = '" + name + "'");
}

// 16. A06 Insecure Design
// Confía en el precio enviado por el cliente.
bool checkout(int itemId, double clientPrice) {
  return payments.charge(clientPrice);
}

// 17. A07 Authentication Failures
// Usa comparación directa y débil para validar credenciales.
bool login(std::string password, std::string expected) {
  return password == expected;
}

// 18. A08 Software or Data Integrity Failures
// Acepta datos serializados sin comprobar firma ni integridad.
Config loadConfig(std::string serialized) {
  return deserialize<Config>(serialized);
}

// 19. A09 Security Logging and Alerting Failures
// Registra credenciales y tokens en texto plano.
void logLogin(std::string user, std::string password, std::string token) {
  logger.info(user + " " + password + " " + token);
}

// 20. A10 Mishandling of Exceptional Conditions
// Oculta el fallo y devuelve un resultado que parece válido.
int loadBalance(int userId) {
  try {
    return db.getBalance(userId);
  } catch (...) {
    return 0;
  }
}