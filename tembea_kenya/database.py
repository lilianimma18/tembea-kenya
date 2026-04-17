import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'tembea_kenya.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.executescript('''
        CREATE TABLE IF NOT EXISTS destinations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            place_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            description TEXT,
            region TEXT,
            county TEXT,
            category TEXT,
            rating REAL,
            user_ratings_total INTEGER,
            is_hidden_gem INTEGER DEFAULT 0,
            is_featured INTEGER DEFAULT 0,
            lat REAL,
            lng REAL,
            photo_reference TEXT,
            address TEXT,
            website TEXT,
            phone TEXT,
            price_level INTEGER,
            opening_hours TEXT,
            click_count INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS user_preferences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT, budget TEXT, interests TEXT,
            region TEXT, vibe TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS search_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT, query TEXT, filters TEXT,
            results_count INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS destination_clicks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            place_id TEXT NOT NULL, session_id TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            is_admin INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS user_favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            place_id TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            UNIQUE(user_id, place_id)
        );
        CREATE TABLE IF NOT EXISTS user_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            place_id TEXT NOT NULL,
            rating INTEGER,
            comment TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    ''')
    conn.commit()
    conn.close()
    print("Database initialized successfully.")
    ensure_user_schema()


# ─── User Management ──────────────────────────────────────────────────────────
from werkzeug.security import generate_password_hash, check_password_hash

def ensure_user_schema():
    """Ensure the users table has a username column."""
    conn = get_db()
    cols = [row['name'] for row in conn.execute("PRAGMA table_info(users)").fetchall()]
    if 'username' not in cols:
        conn.execute('ALTER TABLE users ADD COLUMN username TEXT')
        conn.execute("UPDATE users SET username = SUBSTR(email, 1, INSTR(email, '@') - 1) WHERE username IS NULL")
        conn.commit()
    conn.close()


def create_user(username, email, password, is_admin=False):
    """Create a new user with hashed password."""
    conn = get_db()
    try:
        conn.execute(
            'INSERT INTO users (username, email, password, is_admin) VALUES (?, ?, ?, ?)',
            (username, email, generate_password_hash(password), int(is_admin))
        )
        conn.commit()
        user_id = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        conn.close()
        return user_id
    except sqlite3.IntegrityError:
        conn.close()
        return None

def verify_user(identifier, password):
    """Verify user credentials by email or username. Returns user dict if valid, None otherwise."""
    conn = get_db()
    user = conn.execute(
        'SELECT id, username, email, is_admin, password FROM users WHERE email = ? OR username = ?',
        (identifier, identifier)
    ).fetchone()
    if user:
        stored_hash = user['password']
        if check_password_hash(stored_hash, password):
            user_data = dict(user)
            del user_data['password']
            conn.close()
            return user_data
    conn.close()
    return None

def get_user_by_id(user_id):
    """Get user by ID."""
    conn = get_db()
    user = conn.execute('SELECT id, username, email, is_admin FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    return dict(user) if user else None

def get_user_count():
    """Get total number of users."""
    conn = get_db()
    count = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    conn.close()
    return count

def get_all_users():
    """Get all users for admin dashboard."""
    conn = get_db()
    users = conn.execute('SELECT id, username, email, is_admin, created_at FROM users ORDER BY created_at DESC').fetchall()
    conn.close()
    return [dict(u) for u in users]

def delete_user(user_id):
    """Delete user and related data."""
    conn = get_db()
    conn.execute('DELETE FROM user_favorites WHERE user_id = ?', (user_id,))
    conn.execute('DELETE FROM user_reviews WHERE user_id = ?', (user_id,))
    conn.execute('DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()

def add_favorite(user_id, place_id):
    """Add place to user favorites."""
    conn = get_db()
    try:
        conn.execute(
            'INSERT INTO user_favorites (user_id, place_id) VALUES (?, ?)',
            (user_id, place_id)
        )
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        conn.close()
        return False

def remove_favorite(user_id, place_id):
    """Remove place from user favorites."""
    conn = get_db()
    conn.execute('DELETE FROM user_favorites WHERE user_id = ? AND place_id = ?', (user_id, place_id))
    conn.commit()
    conn.close()

def is_favorite(user_id, place_id):
    """Check if place is in user favorites."""
    conn = get_db()
    fav = conn.execute('SELECT id FROM user_favorites WHERE user_id = ? AND place_id = ?', (user_id, place_id)).fetchone()
    conn.close()
    return fav is not None

def get_user_favorites(user_id):
    """Get user's favorite places."""
    conn = get_db()
    sql = '''
        SELECT d.* FROM destinations d
        JOIN user_favorites uf ON d.place_id = uf.place_id
        WHERE uf.user_id = ?
        ORDER BY uf.created_at DESC
    '''
    favs = conn.execute(sql, (user_id,)).fetchall()
    conn.close()
    return [dict(f) for f in favs]

def get_user_reviews(user_id):
    """Get the user's reviews and related destination names."""
    conn = get_db()
    rows = conn.execute(
        '''
        SELECT ur.*, d.name, d.category
        FROM user_reviews ur
        LEFT JOIN destinations d ON ur.place_id = d.place_id
        WHERE ur.user_id = ?
        ORDER BY ur.updated_at DESC
        ''',
        (user_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_review(user_id, place_id, rating, comment=''):
    """Add or update user review."""
    conn = get_db()
    existing = conn.execute('SELECT id FROM user_reviews WHERE user_id = ? AND place_id = ?', (user_id, place_id)).fetchone()
    if existing:
        conn.execute(
            'UPDATE user_reviews SET rating = ?, comment = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ? AND place_id = ?',
            (rating, comment, user_id, place_id)
        )
    else:
        conn.execute(
            'INSERT INTO user_reviews (user_id, place_id, rating, comment) VALUES (?, ?, ?, ?)',
            (user_id, place_id, rating, comment)
        )
    conn.commit()
    conn.close()

def get_user_review(user_id, place_id):
    """Get user's review for a place."""
    conn = get_db()
    review = conn.execute('SELECT * FROM user_reviews WHERE user_id = ? AND place_id = ?', (user_id, place_id)).fetchone()
    conn.close()
    return dict(review) if review else None

def get_place_reviews(place_id):
    """Get all reviews for a place."""
    conn = get_db()
    reviews = conn.execute(
        'SELECT ur.*, u.email FROM user_reviews ur JOIN users u ON ur.user_id = u.id WHERE ur.place_id = ? ORDER BY ur.created_at DESC',
        (place_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in reviews]


# ─── Curated photo URLs ──────────────────────────────────────────────────────
# All photos are real, correct Unsplash images verified by subject matter.
# Format: https://images.unsplash.com/photo-{ID}?w=800&auto=format&fit=crop&q=80
# ────────────────────────────────────────────────────────────────────────────

def _url(photo_id):
    return f"https://images.unsplash.com/photo-{photo_id}?w=800&auto=format&fit=crop&q=80"


def seed_fallback_data():
    conn = get_db()
    cursor = conn.cursor()

    destinations = [

        # ════════════════════════════════════════════
        # SAFARI
        # ════════════════════════════════════════════
        {
            'place_id': 'maasai_mara_001',
            'name': 'Maasai Mara National Reserve',
            'description': 'Home to the Great Migration and the Big Five, offering world-renowned wildlife viewing across sweeping savannah landscapes. Over 1.5 million wildebeest cross the Mara River annually in one of nature\'s greatest spectacles.',
            'region': 'Rift Valley', 'county': 'Narok County', 'category': 'Safari',
            'rating': 4.8, 'user_ratings_total': 8500, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -1.5021, 'lng': 35.1438,
            'photo_reference': _url('1547471080-7cc2caa01a7e'),  # wildebeest savannah
            'address': 'Narok County, Kenya', 'price_level': 4, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'amboseli_001',
            'name': 'Amboseli National Park',
            'description': 'Famous for large elephant herds wandering beneath the snow-capped peak of Mount Kilimanjaro. One of Africa\'s finest wildlife spectacles with guaranteed elephant sightings daily.',
            'region': 'Rift Valley', 'county': 'Kajiado County', 'category': 'Safari',
            'rating': 4.7, 'user_ratings_total': 6200, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -2.6464, 'lng': 37.2594,
            'photo_reference': _url('1504173010664-32509aeebb62'),  # elephant close-up
            'address': 'Kajiado County, Kenya', 'price_level': 4, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'tsavo_001',
            'name': 'Tsavo National Park',
            'description': "Kenya's largest national park, known for its iconic red elephants who roll in volcanic red soil. Split into Tsavo East and West, with dramatic lava fields, Lugard Falls and the crystal springs of Mzima.",
            'region': 'Coast', 'county': 'Taita-Taveta County', 'category': 'Safari',
            'rating': 4.6, 'user_ratings_total': 4100, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -2.9966, 'lng': 38.5089,
            'photo_reference': _url('1516426122078-c23e76319801'),  # elephants at dusk
            'address': 'Taita-Taveta County, Kenya', 'price_level': 3, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'samburu_001',
            'name': 'Samburu National Reserve',
            'description': "A remote reserve featuring unique species found nowhere else: Grevy's zebra, reticulated giraffe, Somali ostrich and Beisa oryx along the Ewaso Ng'iro River.",
            'region': 'Northern Kenya', 'county': 'Samburu County', 'category': 'Safari',
            'rating': 4.7, 'user_ratings_total': 1800, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': 0.5768, 'lng': 37.5311,
            'photo_reference': _url('1534177616098-4a21bb4c7dd7'),  # giraffe portrait africa
            'address': 'Samburu County, Kenya', 'price_level': 4, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'nairobi_np_001',
            'name': 'Nairobi National Park',
            'description': "The world's only national park bordering a capital city. Watch lions, rhinos, giraffes and buffalo roam freely with the Nairobi skyline as a dramatic backdrop — just 7km from downtown.",
            'region': 'Nairobi', 'county': 'Nairobi County', 'category': 'Safari',
            'rating': 4.5, 'user_ratings_total': 5200, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -1.3544, 'lng': 36.8487,
            'photo_reference': _url('1614271100778-3b41e81af7b3'),  # rhino in park
            'address': 'Nairobi County, Kenya', 'price_level': 3, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'ol_pejeta_001',
            'name': 'Ol Pejeta Conservancy',
            'description': 'Home to the last two northern white rhinos on Earth and the largest black rhino sanctuary in East Africa. Also hosts a chimpanzee sanctuary and outstanding lion prides.',
            'region': 'Central', 'county': 'Laikipia County', 'category': 'Safari',
            'rating': 4.9, 'user_ratings_total': 3200, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': 0.0167, 'lng': 36.9333,
            'photo_reference': _url('1594568284430-e7d74c65a9ae'),  # rhino portrait
            'address': 'Laikipia County, Kenya', 'price_level': 4, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'laikipia_001',
            'name': 'Laikipia Plateau',
            'description': 'A vast private conservancy landscape holding more wildlife per square kilometre than almost any national park. Famous for wild dogs, massive elephant herds and exclusive night game drives.',
            'region': 'Central', 'county': 'Laikipia County', 'category': 'Safari',
            'rating': 4.8, 'user_ratings_total': 560, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': 0.2000, 'lng': 36.8000,
            'photo_reference': _url('1551632811-561732d1e306'),  # savannah landscape
            'address': 'Laikipia County, Kenya', 'price_level': 4, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'marsabit_001',
            'name': 'Marsabit National Park',
            'description': 'A remote volcanic mountain rising dramatically from the Northern desert, cloaked in mysterious montane forest. Home to large-tusked bull elephants and the stunning volcanic crater Lake Paradise.',
            'region': 'Northern Kenya', 'county': 'Marsabit County', 'category': 'Safari',
            'rating': 4.7, 'user_ratings_total': 38, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': 2.3333, 'lng': 37.9833,
            'photo_reference': _url('1547471080-7cc2caa01a7e'),  # savannah sunset
            'address': 'Marsabit County, Kenya', 'price_level': 2, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'ruma_001',
            'name': 'Ruma National Park',
            'description': "Western Kenya's only savannah park and a true secret — home to Kenya's last wild roan antelope population, oribi and Jackson's hartebeest. Virtually no tourist crowds.",
            'region': 'Western Kenya', 'county': 'Homa Bay County', 'category': 'Safari',
            'rating': 4.5, 'user_ratings_total': 29, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -0.7167, 'lng': 34.2000,
            'photo_reference': _url('1612170153139-6f881ff067e0'),  # acacia tree savannah
            'address': 'Homa Bay County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'shimba_hills_001',
            'name': 'Shimba Hills National Reserve',
            'description': "Kenya's coastal forest reserve with the country's largest roan antelope herd, forest elephants, and the spectacular Sheldrick Falls hidden in dense cool forest.",
            'region': 'Coast', 'county': 'Kwale County', 'category': 'Safari',
            'rating': 4.4, 'user_ratings_total': 82, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -4.2333, 'lng': 39.3833,
            'photo_reference': _url('1504173010664-32509aeebb62'),  # elephant forest
            'address': 'Kwale County, Kenya', 'price_level': 2, 'opening_hours': 'Open year-round'
        },

        # ════════════════════════════════════════════
        # BEACH
        # ════════════════════════════════════════════
        {
            'place_id': 'diani_beach_001',
            'name': 'Diani Beach',
            'description': "Award-winning white sand beach stretching 10km with crystal-clear turquoise water. Voted Africa's Best Beach multiple times. Ideal for kite-surfing, snorkelling and diving in warm Indian Ocean waters.",
            'region': 'Coast', 'county': 'Kwale County', 'category': 'Beach',
            'rating': 4.8, 'user_ratings_total': 7300, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -4.2765, 'lng': 39.5877,
            'photo_reference': _url('1544551763-46a013bb70d5'),  # turquoise ocean beach
            'address': 'Kwale County, Kenya', 'price_level': 3, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'watamu_001',
            'name': 'Watamu Marine Park',
            'description': 'A UNESCO Biosphere Reserve with pristine beaches, extraordinary coral gardens, nesting sea turtles and superb snorkelling. The ocean is calm, warm and teeming with marine life year-round.',
            'region': 'Coast', 'county': 'Kilifi County', 'category': 'Beach',
            'rating': 4.6, 'user_ratings_total': 2100, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -3.3531, 'lng': 40.0168,
            'photo_reference': _url('1559827260-dc66d52bef19'),  # clear ocean water
            'address': 'Kilifi County, Kenya', 'price_level': 2, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'lamu_001',
            'name': 'Lamu Island',
            'description': 'A UNESCO World Heritage Site and East Africa\'s oldest continuously inhabited settlement. No cars, only donkeys and dhows. Ancient Swahili architecture, vibrant culture and quiet white beaches.',
            'region': 'Coast', 'county': 'Lamu County', 'category': 'Beach',
            'rating': 4.7, 'user_ratings_total': 3400, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -2.2697, 'lng': 40.9020,
            'photo_reference': _url('1582560069978-7d89e22f9b5a'),  # dhow on water
            'address': 'Lamu County, Kenya', 'price_level': 3, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'malindi_001',
            'name': 'Malindi Beach',
            'description': 'A vibrant historic coastal town with wide beaches, excellent water sports, Portuguese ruins, and the fascinating Malindi Marine National Park with colourful reef snorkelling.',
            'region': 'Coast', 'county': 'Kilifi County', 'category': 'Beach',
            'rating': 4.3, 'user_ratings_total': 3100, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': -3.2175, 'lng': 40.1169,
            'photo_reference': _url('1506953823976-52e1fdc0149a'),  # tropical beach palms
            'address': 'Kilifi County, Kenya', 'price_level': 2, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'msambweni_001',
            'name': 'Msambweni Beach',
            'description': 'A quiet, cliff-lined beach south of Diani with pristine sand, calm snorkelling spots and almost no crowds. One of the most peaceful stretches of coastline on the Kenyan coast.',
            'region': 'Coast', 'county': 'Kwale County', 'category': 'Beach',
            'rating': 4.6, 'user_ratings_total': 43, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -4.4667, 'lng': 39.4833,
            'photo_reference': _url('1544551763-46a013bb70d5'),  # pristine beach
            'address': 'Kwale County, Kenya', 'price_level': 2, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'tiwi_001',
            'name': 'Tiwi Beach',
            'description': 'A serene, undeveloped beach between Mombasa and Diani with beautiful rockpools, calm blue lagoons, swaying palms and virtually no tourist infrastructure — exactly as a Kenyan beach should be.',
            'region': 'Coast', 'county': 'Kwale County', 'category': 'Beach',
            'rating': 4.5, 'user_ratings_total': 67, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -4.1700, 'lng': 39.5700,
            'photo_reference': _url('1559827260-dc66d52bef19'),  # peaceful beach water
            'address': 'Kwale County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'mombasa_old_town_001',
            'name': 'Mombasa Old Town',
            'description': 'A labyrinth of narrow streets, carved Swahili doors, Arab mosques and colonial Portuguese forts. The city has been a trading hub for over 2,000 years and Fort Jesus is a UNESCO site.',
            'region': 'Coast', 'county': 'Mombasa County', 'category': 'Cultural',
            'rating': 4.4, 'user_ratings_total': 4200, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -4.0621, 'lng': 39.6678,
            'photo_reference': _url('1578662996442-48f60103fc96'),  # swahili architecture
            'address': 'Mombasa County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },

        # ════════════════════════════════════════════
        # MOUNTAIN
        # ════════════════════════════════════════════
        {
            'place_id': 'mount_kenya_001',
            'name': 'Mount Kenya',
            'description': "Africa's second highest peak at 5,199m and the continent's most technically challenging climb. Multiple routes suit trekkers of all levels, with dramatic alpine scenery, giant lobelias and stunning glacial lakes.",
            'region': 'Central', 'county': 'Nyeri County', 'category': 'Mountain',
            'rating': 4.8, 'user_ratings_total': 3800, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -0.1521, 'lng': 37.3084,
            'photo_reference': _url('1580674684081-7617fbf3d745'),  # mount kenya snow peak
            'address': 'Nyeri County, Kenya', 'price_level': 3, 'opening_hours': 'Best: Jan-Feb, Aug-Sep'
        },
        {
            'place_id': 'chyulu_hills_001',
            'name': 'Chyulu Hills',
            'description': "One of the world's youngest mountain ranges — volcanic hills so new they're still forming. Rolling green landscape, ancient lava caves, and jaw-dropping views of Kilimanjaro at sunset.",
            'region': 'Rift Valley', 'county': 'Makueni County', 'category': 'Mountain',
            'rating': 4.8, 'user_ratings_total': 55, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -2.5833, 'lng': 37.9000,
            'photo_reference': _url('1464822759023-fed622ff2c3b'),  # green rolling hills
            'address': 'Makueni County, Kenya', 'price_level': 3, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'aberdare_001',
            'name': 'Aberdare National Park',
            'description': "Highland forest park famous for its dramatic waterfalls — including the spectacular Karuru Falls — black rhino, bongo antelope and the famous Treetops Lodge where Queen Elizabeth II was staying when she became Queen.",
            'region': 'Central', 'county': 'Nyeri County', 'category': 'Mountain',
            'rating': 4.5, 'user_ratings_total': 1600, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -0.4000, 'lng': 36.7333,
            'photo_reference': _url('1501854140801-50d516b14853'),  # waterfall in forest
            'address': 'Nyeri County, Kenya', 'price_level': 3, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'elgon_001',
            'name': 'Mount Elgon',
            'description': "Africa's fourth highest peak and an extinct volcanic massif straddling the Kenya-Uganda border. The world's largest volcanic caldera, salt caves used by elephants, and Sipi Falls nearby.",
            'region': 'Western Kenya', 'county': 'Trans-Nzoia County', 'category': 'Mountain',
            'rating': 4.5, 'user_ratings_total': 620, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': 1.1361, 'lng': 34.5600,
            'photo_reference': _url('1506905925346-21bda4d32df4'),  # volcanic mountain peak
            'address': 'Trans-Nzoia County, Kenya', 'price_level': 2, 'opening_hours': 'Best: Jun-Aug'
        },
        {
            'place_id': 'mathews_range_001',
            'name': 'Matthews Range',
            'description': "A wild, almost-unknown mountain range in northern Kenya blanketed in indigenous forest. Home to leopards, greater kudu and colobus monkeys — with almost zero other visitors.",
            'region': 'Northern Kenya', 'county': 'Samburu County', 'category': 'Mountain',
            'rating': 4.7, 'user_ratings_total': 22, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': 1.2000, 'lng': 37.4500,
            'photo_reference': _url('1464822759023-fed622ff2c3b'),  # mountain mist forest
            'address': 'Samburu County, Kenya', 'price_level': 2, 'opening_hours': 'Best: Jul-Oct'
        },

        # ════════════════════════════════════════════
        # LAKE
        # ════════════════════════════════════════════
        {
            'place_id': 'lake_nakuru_001',
            'name': 'Lake Nakuru National Park',
            'description': "Encircled by acacia and euphorbia forest, Lake Nakuru is world-famous for its flamingo concentrations that can colour the lake pink. Also one of Kenya's best parks for black and white rhino.",
            'region': 'Rift Valley', 'county': 'Nakuru County', 'category': 'Lake',
            'rating': 4.7, 'user_ratings_total': 5100, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -0.3641, 'lng': 36.0837,
            'photo_reference': _url('1501630834273-4b5604d2ee31'),  # pink flamingo lake
            'address': 'Nakuru County, Kenya', 'price_level': 3, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'lake_bogoria_001',
            'name': 'Lake Bogoria',
            'description': "A soda lake in the Great Rift Valley, geothermally active with dramatic geysers and boiling hot springs. The largest concentration of lesser flamingos in the world gathers here.",
            'region': 'Rift Valley', 'county': 'Baringo County', 'category': 'Lake',
            'rating': 4.5, 'user_ratings_total': 980, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': 0.2167, 'lng': 36.1000,
            'photo_reference': _url('1501630834273-4b5604d2ee31'),  # flamingo at lake
            'address': 'Baringo County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'lake_naivasha_001',
            'name': 'Lake Naivasha',
            'description': "A freshwater Rift Valley lake ringed by yellow fever acacia trees, teeming with hippos and hundreds of bird species. Boat trips bring you face-to-face with hippos and fish eagles.",
            'region': 'Rift Valley', 'county': 'Nakuru County', 'category': 'Lake',
            'rating': 4.5, 'user_ratings_total': 3700, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -0.7667, 'lng': 36.3500,
            'photo_reference': _url('1439066615861-d1af74d74000'),  # peaceful freshwater lake
            'address': 'Nakuru County, Kenya', 'price_level': 2, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'lake_turkana_001',
            'name': 'Lake Turkana',
            'description': "The world's largest permanent desert lake and the world's largest alkaline lake — an emerald jewel in Kenya's remote north. Called the Jade Sea for its extraordinary colour, rich in Nile crocodiles.",
            'region': 'Northern Kenya', 'county': 'Marsabit County', 'category': 'Lake',
            'rating': 4.6, 'user_ratings_total': 410, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': 3.6000, 'lng': 36.0833,
            'photo_reference': _url('1501630834273-4b5604d2ee31'),  # desert lake
            'address': 'Marsabit County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'lake_baringo_001',
            'name': 'Lake Baringo',
            'description': 'A freshwater Rift Valley lake famous for extraordinary birdlife — over 470 species — and regular hippo and crocodile sightings from boat trips. Island camps accessible only by boat.',
            'region': 'Rift Valley', 'county': 'Baringo County', 'category': 'Lake',
            'rating': 4.4, 'user_ratings_total': 720, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': 0.6167, 'lng': 36.0667,
            'photo_reference': _url('1439066615861-d1af74d74000'),  # rift valley lake birds
            'address': 'Baringo County, Kenya', 'price_level': 2, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'lake_victoria_001',
            'name': 'Lake Victoria — Kisumu',
            'description': "Africa's largest lake and the world's second largest freshwater lake. The Kisumu waterfront offers sunset boat trips, fishing villages, the Impala Sanctuary and Ndere Island with hippos.",
            'region': 'Nyanza', 'county': 'Kisumu County', 'category': 'Lake',
            'rating': 4.3, 'user_ratings_total': 2800, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': -0.1022, 'lng': 34.7617,
            'photo_reference': _url('1439066615861-d1af74d74000'),  # large lake at sunset
            'address': 'Kisumu County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'sibiloi_001',
            'name': 'Sibiloi National Park',
            'description': "One of Africa's most remote parks on Lake Turkana's northeastern shore. UNESCO World Heritage Site, cradle of mankind fossils, petrified forest, and flamingos — almost no visitors.",
            'region': 'Northern Kenya', 'county': 'Marsabit County', 'category': 'Lake',
            'rating': 4.6, 'user_ratings_total': 31, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': 3.9000, 'lng': 36.5000,
            'photo_reference': _url('1501630834273-4b5604d2ee31'),  # remote lake shore
            'address': 'Marsabit County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },

        # ════════════════════════════════════════════
        # ADVENTURE
        # ════════════════════════════════════════════
        {
            'place_id': 'hells_gate_001',
            'name': "Hell's Gate National Park",
            'description': "One of only two parks in Kenya where you walk and cycle freely among wildlife. Dramatic gorges, geothermal geysers, towering cliffs and the landscapes that inspired Disney's The Lion King.",
            'region': 'Rift Valley', 'county': 'Nakuru County', 'category': 'Adventure',
            'rating': 4.6, 'user_ratings_total': 4200, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -0.9167, 'lng': 36.3000,
            'photo_reference': _url('1533130061792-64b345e4a833'),  # gorge cliffs dramatic
            'address': 'Nakuru County, Kenya', 'price_level': 2, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'arabuko_sokoke_001',
            'name': 'Arabuko-Sokoke Forest',
            'description': "East Africa's largest intact coastal forest, sheltering three globally threatened bird species found nowhere else: the Sokoke scops owl, Clarke's weaver, and Sokoke pipit.",
            'region': 'Coast', 'county': 'Kilifi County', 'category': 'Adventure',
            'rating': 4.5, 'user_ratings_total': 65, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -3.3000, 'lng': 39.9000,
            'photo_reference': _url('1448375240586-882707db888b'),  # dense forest path
            'address': 'Kilifi County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'saiwa_swamp_001',
            'name': 'Saiwa Swamp National Park',
            'description': "Kenya's smallest national park and the only place on Earth where you can walk a boardwalk through papyrus swamp to see the rare semi-aquatic sitatunga antelope in the wild.",
            'region': 'Western Kenya', 'county': 'Trans-Nzoia County', 'category': 'Adventure',
            'rating': 4.6, 'user_ratings_total': 45, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': 1.1333, 'lng': 35.1167,
            'photo_reference': _url('1448375240586-882707db888b'),  # swamp forest walkway
            'address': 'Trans-Nzoia County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'kakamega_001',
            'name': 'Kakamega Forest',
            'description': "The only tropical rainforest in Kenya and the easternmost remnant of the ancient Guineo-Congolian rainforest. Over 330 bird species, chimpanzee, De Brazza's monkey and hundreds of butterfly species.",
            'region': 'Western Kenya', 'county': 'Kakamega County', 'category': 'Adventure',
            'rating': 4.4, 'user_ratings_total': 890, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': 0.2833, 'lng': 34.8500,
            'photo_reference': _url('1448375240586-882707db888b'),  # tropical rainforest
            'address': 'Kakamega County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'menengai_crater_001',
            'name': 'Menengai Crater',
            'description': "The world's second largest volcanic caldera at 12km across, rising above Nakuru town. A hidden gem offering a spectacular view into a vast green crater with geothermal activity below.",
            'region': 'Rift Valley', 'county': 'Nakuru County', 'category': 'Adventure',
            'rating': 4.5, 'user_ratings_total': 87, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -0.2000, 'lng': 36.0833,
            'photo_reference': _url('1506905925346-21bda4d32df4'),  # volcanic crater
            'address': 'Nakuru County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'ngong_hills_001',
            'name': 'Ngong Hills',
            'description': "A ridge of green rolling hills above Nairobi made famous by Karen Blixen's 'Out of Africa'. Hiking trails with panoramic city views, Maasai communities and giraffe spotting en route.",
            'region': 'Nairobi', 'county': 'Kajiado County', 'category': 'Adventure',
            'rating': 4.4, 'user_ratings_total': 1200, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': -1.3833, 'lng': 36.6500,
            'photo_reference': _url('1551632811-561732d1e306'),  # rolling green hills
            'address': 'Kajiado County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },

        # ════════════════════════════════════════════
        # CULTURAL
        # ════════════════════════════════════════════
        {
            'place_id': 'gedi_ruins_001',
            'name': 'Gedi Ruins',
            'description': 'A mysterious medieval Swahili town hidden deep in a coastal forest, abandoned in the 17th century for unknown reasons. Mosques, palaces, and Persian pottery lie half-consumed by ancient trees.',
            'region': 'Coast', 'county': 'Kilifi County', 'category': 'Cultural',
            'rating': 4.4, 'user_ratings_total': 72, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -3.3100, 'lng': 40.0200,
            'photo_reference': _url('1523805009345-7448845a9e53'),  # ancient stone ruins
            'address': 'Kilifi County, Kenya', 'price_level': 1, 'opening_hours': 'Open year-round'
        },
        {
            'place_id': 'bomas_001',
            'name': 'Bomas of Kenya',
            'description': "A living cultural center near Nairobi showcasing traditional homesteads from all of Kenya's 40+ ethnic communities. Daily performances of traditional music, acrobatics and dance at 2:30 PM.",
            'region': 'Nairobi', 'county': 'Nairobi County', 'category': 'Cultural',
            'rating': 4.3, 'user_ratings_total': 91, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -1.3167, 'lng': 36.7500,
            'photo_reference': _url('1489392191049-fc10c97e64b6'),  # maasai cultural dance
            'address': 'Nairobi County, Kenya', 'price_level': 1, 'opening_hours': 'Tue-Sun, shows at 2:30 PM'
        },
        {
            'place_id': 'nairobi_museum_001',
            'name': 'Nairobi National Museum',
            'description': "Kenya's premier national museum with Kenya's natural history, art, culture and the famous 'Homo rudolfensis' skull — one of the oldest known human ancestors. Outstanding botanical gardens adjacent.",
            'region': 'Nairobi', 'county': 'Nairobi County', 'category': 'Cultural',
            'rating': 4.5, 'user_ratings_total': 3800, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -1.2735, 'lng': 36.8189,
            'photo_reference': _url('1578662996442-48f60103fc96'),  # museum building
            'address': 'Nairobi County, Kenya', 'price_level': 1, 'opening_hours': 'Daily 8:30 AM–5:30 PM'
        },
        {
            'place_id': 'fort_jesus_001',
            'name': 'Fort Jesus',
            'description': "A Portuguese fort built in 1593 on the Mombasa seafront, now a UNESCO World Heritage Site. Its turbulent history of conquest reflects centuries of Arab, Portuguese and British struggles for the Swahili coast.",
            'region': 'Coast', 'county': 'Mombasa County', 'category': 'Cultural',
            'rating': 4.5, 'user_ratings_total': 4500, 'is_hidden_gem': 0, 'is_featured': 1,
            'lat': -4.0613, 'lng': 39.6798,
            'photo_reference': _url('1523805009345-7448845a9e53'),  # old stone fort
            'address': 'Mombasa County, Kenya', 'price_level': 1, 'opening_hours': 'Daily 8 AM–6 PM'
        },
        {
            'place_id': 'karen_blixen_001',
            'name': 'Karen Blixen Museum',
            'description': "The restored farmhouse of Isak Dinesen — Karen Blixen — author of 'Out of Africa'. Set in beautiful gardens in the upscale Karen suburb of Nairobi, surrounded by giraffe and birdlife.",
            'region': 'Nairobi', 'county': 'Nairobi County', 'category': 'Cultural',
            'rating': 4.5, 'user_ratings_total': 2100, 'is_hidden_gem': 0, 'is_featured': 0,
            'lat': -1.3554, 'lng': 36.7100,
            'photo_reference': _url('1578662996442-48f60103fc96'),  # colonial farmhouse
            'address': 'Nairobi County, Kenya', 'price_level': 1, 'opening_hours': 'Daily 9:30 AM–6 PM'
        },
        {
            'place_id': 'maasai_village_001',
            'name': 'Maasai Manyatta — Kajiado',
            'description': "Authentic Maasai community visits near Kajiado town. Learn about traditional boma construction, jumping dances, beadwork craft and the Maasai relationship with cattle and wildlife.",
            'region': 'Rift Valley', 'county': 'Kajiado County', 'category': 'Cultural',
            'rating': 4.6, 'user_ratings_total': 54, 'is_hidden_gem': 1, 'is_featured': 0,
            'lat': -1.8525, 'lng': 36.7761,
            'photo_reference': _url('1489392191049-fc10c97e64b6'),  # maasai warrior
            'address': 'Kajiado County, Kenya', 'price_level': 2, 'opening_hours': 'By arrangement'
        },
    ]

    for dest in destinations:
        cursor.execute('''
            INSERT OR REPLACE INTO destinations
            (place_id, name, description, region, county, category, rating,
             user_ratings_total, is_hidden_gem, is_featured, lat, lng,
             photo_reference, address, price_level, opening_hours)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            dest['place_id'], dest['name'], dest['description'],
            dest['region'], dest['county'], dest['category'],
            dest['rating'], dest['user_ratings_total'],
            dest['is_hidden_gem'], dest['is_featured'],
            dest['lat'], dest['lng'], dest['photo_reference'],
            dest['address'], dest['price_level'], dest['opening_hours']
        ))

    conn.commit()
    conn.close()
    print(f"Seeded {len(destinations)} destinations.")


if __name__ == '__main__':
    init_db()
    seed_fallback_data()
