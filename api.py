from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3

app = Flask(__name__)
CORS(
    app,
    resources={r"/api/*": {"origins": ["http://localhost:5500", "http://127.0.0.1:5500",]}},
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
    supports_credentials=False,  # mets True si tu utilises des cookies plus tard
)

# ==========================
#       PARTIE BDD
# ==========================

# Connexion à la BDD
def get_conn():
    conn = sqlite3.connect("projet_y.db")
    conn.row_factory = sqlite3.Row  # pour récupérer des dict
    return conn

# Création d'un utilisateur
def create_user(pseudo, password_hash):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        "INSERT INTO users (pseudo, password_hash) VALUES (?, ?)",
        (pseudo, password_hash)
    )

    conn.commit()
    conn.close()

# Récupérer un utilisateur via son pseudo
def get_user_by_pseudo(pseudo):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        "SELECT * FROM users WHERE pseudo = ?",
        (pseudo,)
    )

    user = cur.fetchone()
    conn.close()
    return user

# Création d'un post
def create_post(user_id, content=None, image_url=None):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        "INSERT INTO posts (user_id, content, image_url) VALUES (?, ?, ?)",
        (user_id, content, image_url)
    )

    conn.commit()
    conn.close()

# Like d'un post
def like_post(user_id, post_id):
    conn = get_conn()
    cur = conn.cursor()

    try:
        cur.execute(
            "INSERT INTO likes (user_id, post_id) VALUES (?, ?)",
            (user_id, post_id)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        # Le user a déjà liké ce post
        cur.execute(
            "DELETE FROM likes WHERE user_id = ? and post_id = ?", (user_id,post_id)
        )
        conn.commit()
        pass

    conn.close()

# Récupérer tous les posts
def get_all_posts():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT p.*,
               u.pseudo,
               (SELECT COUNT(*) FROM likes WHERE post_id = p.id) AS likes
        FROM posts p
        JOIN users u ON u.id = p.user_id
        ORDER BY p.created_at DESC
    """)

    posts = [dict(row) for row in cur.fetchall()]
    conn.close()
    return posts


def get_post_by_id(post_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM posts WHERE id = ?", (post_id,))
    post = cur.fetchone()
    conn.close()
    return post


def delete_post(post_id):
    conn = get_conn()
    cur = conn.cursor()

    # supprime les likes liés (pour éviter les FK / données orphelines)
    cur.execute("DELETE FROM likes WHERE post_id = ?", (post_id,))
    cur.execute("DELETE FROM posts WHERE id = ?", (post_id,))

    conn.commit()
    conn.close()



# ==========================
#       PARTIE ROUTES API
# ==========================

# Test simple
@app.route("/")
def home():
    return "API projet_y OK"

# --------------------------
#   USERS
# --------------------------

# Création d'un user (inscription)
# POST /api/users  JSON : { "pseudo": "...", "password": "..." }
@app.route("/api/users", methods=["POST"])
def api_create_user():
    data = request.get_json() or {}

    pseudo = data.get("pseudo")
    password = data.get("password")  # ici tu peux hasher si tu veux

    if not pseudo or not password:
        return jsonify({"error": "pseudo et password obligatoires"}), 400

    # pour un vrai projet : hasher le mot de passe
    password_hash = password  # à remplacer plus tard par un hash

    try:
        create_user(pseudo, password_hash)
    except sqlite3.IntegrityError:
        return jsonify({"error": "pseudo déjà utilisé"}), 409

    user = get_user_by_pseudo(pseudo)
    return jsonify({"message": "utilisateur créé", "user": {"pseudo": pseudo, "id": user["id"]}}), 201



@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json() or {}
    pseudo = data.get("pseudo")
    password = data.get("password")

    if not pseudo or not password:
        return jsonify({"error": "pseudo et password obligatoires"}), 400

    user = get_user_by_pseudo(pseudo)
    if not user:
        return jsonify({"error": "utilisateur introuvable"}), 404

    # ⚠️ pour l'instant tu compares en clair (OK pour projet lycée local)
    if user["password_hash"] != password:
        return jsonify({"error": "mot de passe incorrect"}), 401

    return jsonify({
        "message": "connecté",
        "user": {"id": user["id"], "pseudo": user["pseudo"]}
    }), 200



# Récupérer un user par pseudo (ex: pour login)
# GET /api/users/rayan
@app.route("/api/users/<pseudo>", methods=["GET"])
def api_get_user(pseudo):
    user = get_user_by_pseudo(pseudo)
    if not user:
        return jsonify({"error": "utilisateur introuvable"}), 404

    user_dict = {
        "id": user["id"],
        "pseudo": user["pseudo"],
        "created_at": user["created_at"],
    }
    return jsonify(user_dict)


# --------------------------
#   POSTS
# --------------------------

# Récupérer tous les posts
# GET /api/posts
@app.route("/api/posts", methods=["GET"])
def api_get_posts():
    posts = get_all_posts()
    return jsonify(posts)


# Création d'un post
# POST /api/posts  JSON : { "user_id": 1, "content": "...", "image_url": "..." }
@app.route("/api/posts", methods=["POST"])
def api_create_post():
    data = request.get_json() or {}

    user_id = data.get("user_id")
    content = data.get("content")
    image_url = data.get("image_url")

    if not user_id:
        return jsonify({"error": "user_id obligatoire"}), 400

    create_post(user_id, content, image_url)
    return jsonify({"message": "post créé"}), 201

@app.route("/api/posts/<int:post_id>", methods=["DELETE"])
def api_delete_post(post_id):
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")

    if not user_id:
        return jsonify({"error": "user_id obligatoire"}), 400

    post = get_post_by_id(post_id)
    if not post:
        return jsonify({"error": "post introuvable"}), 404

    # ✅ sécurité : seul l'auteur peut delete
    if int(post["user_id"]) != int(user_id):
        return jsonify({"error": "interdit : pas l'auteur du post"}), 403

    delete_post(post_id)
    return jsonify({"message": "post supprimé"}), 200



# --------------------------
#   LIKES
# --------------------------

# Like un post
# POST /api/posts/<post_id>/like   JSON : { "user_id": 1 }
@app.route("/api/posts/<int:post_id>/like", methods=["POST"])
def api_like_post(post_id):
    data = request.get_json() or {}
    user_id = data.get("user_id")

    if not user_id:
        return jsonify({"error": "user_id obligatoire"}), 400

    like_post(user_id, post_id)
    return jsonify({"message": "like pris en compte"}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

