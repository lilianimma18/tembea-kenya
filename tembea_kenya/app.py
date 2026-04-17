import os
import sys
import json
import uuid
import random
from functools import wraps
from flask import (Flask, render_template, request, jsonify,
                   redirect, url_for, session, abort)
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash
from database import (get_db, init_db, seed_fallback_data, create_user,
                      verify_user, get_user_by_id, get_user_count, get_all_users,
                      delete_user, add_favorite, remove_favorite, is_favorite,
                      get_user_favorites, get_user_reviews, add_review, get_user_review, get_place_reviews)

# Load environment variables
load_dotenv()

sys.path.insert(0, os.path.dirname(__file__))
from services.places_service import (
    get_recommendations, get_fallback_image,
    fetch_place_details, get_photo_url, is_hidden_gem,
    sync_places_to_db, GOOGLE_API_KEY, fetch_nearby_places
)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'tembea-kenya-secret-2026')

KENYA_FUN_FACTS = [
    "Kenya is home to the world's greatest wildlife spectacle — the Great Wildebeest Migration, where over 1.5 million animals cross the Mara River annually.",
    "The Maasai Mara ecosystem supports the highest lion density in Africa, with over 850 lions roaming its plains.",
    "Kenya straddles the equator, meaning you can stand in both the Northern and Southern hemispheres simultaneously at the Equator Monument in Nanyuki.",
    "Lake Turkana in northern Kenya is the world's largest permanent desert lake and the world's largest alkaline lake.",
    "Kenya has produced more Olympic long-distance running champions than any other country — Kenyans have won over 100 Olympic medals in athletics alone.",
    "The Lamu Old Town is East Africa's oldest and best-preserved Swahili settlement, founded in the 14th century with no motorised vehicles on its streets.",
    "Mount Kenya, at 5,199m, is Africa's second-highest peak and the only mountain on the equator to have permanent glaciers.",
    "Kenya's Rift Valley is part of the Great Rift Valley — a 6,000km geological fracture stretching from Lebanon to Mozambique.",
    "The endangered Grevy's Zebra, which has narrower stripes than common zebras, can only be found in Kenya's Samburu region.",
    "Arabuko-Sokoke Forest is East Africa's largest intact coastal forest and is home to three globally threatened bird species found nowhere else.",
    "Kenya was the birthplace of the Safari — the word 'safari' comes from the Swahili word meaning 'journey'.",
    "Diani Beach has won the World's Leading Beach in Africa award at the World Travel Awards multiple times.",
    "Hell's Gate National Park inspired the landscapes in Disney's The Lion King — and you can cycle freely among wildlife there.",
    "Kenya's coast has been a centre of Indian Ocean trade for over 2,000 years, evidenced by artefacts found at Gedi Ruins.",
    "The Tana River, Kenya's longest at 1,000km, originates on the slopes of Mount Kenya and flows to the Indian Ocean.",
    "Lake Bogoria and Lake Nakuru together can host over 1.5 million flamingos — one of the greatest concentrations of wildlife on Earth.",
    "The Maasai community has co-existed with wildlife for centuries, their traditional land management conserving biodiversity across the savannah.",
    "Kakamega Forest in western Kenya is the easternmost remnant of the ancient Guineo-Congolian rainforest.",
]

KENYA_REGIONS = [
    'Nairobi', 'Coast', 'Rift Valley', 'Central',
    'Western Kenya', 'Northern Kenya', 'Nyanza', 'Eastern'
]

def get_session_id():
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
    return session['session_id']

def log_search(query, filters, results_count):
    conn = get_db()
    conn.execute(
        'INSERT INTO search_logs (session_id, query, filters, results_count) VALUES (?, ?, ?, ?)',
        (get_session_id(), query, json.dumps(filters), results_count)
    )
    conn.commit()
    conn.close()

def enrich_destination(d):
    d = dict(d)
    photo_ref = d.get('photo_reference')
    if photo_ref and photo_ref.startswith('http'):
        d['image_url'] = photo_ref
    elif photo_ref and GOOGLE_API_KEY:
        d['image_url'] = get_photo_url(photo_ref)
    else:
        d['image_url'] = get_fallback_image(d.get('category', 'Safari'), d.get('name', ''))
    # Human-readable price label
    price_labels = {1: 'Ksh <3K', 2: 'Ksh 3–8K', 3: 'Ksh 8–20K', 4: 'Ksh 20K+'}
    d['price_label'] = price_labels.get(d.get('price_level'), '')
    # Star rating string
    rating = d.get('rating') or 0
    d['rating_str'] = f"{rating:.1f}"
    return d

# ── Admin & Auth Helpers ────────────────────────────

def init_admin():
    """Initialize or update the admin user from environment settings."""
    admin_user = os.environ.get('ADMIN_USERNAME', 'admin')
    admin_pass = os.environ.get('ADMIN_PASSWORD', 'admin123')
    admin_email = f"{admin_user}@tembea.local"

    conn = get_db()
    existing = conn.execute(
        'SELECT id, username, email FROM users WHERE is_admin=1 ORDER BY created_at ASC LIMIT 1'
    ).fetchone()
    if existing:
        existing = dict(existing)
        if existing['username'] != admin_user or existing['email'] != admin_email:
            conn.execute(
                'UPDATE users SET username = ?, email = ?, password = ? WHERE id = ?',
                (admin_user, admin_email, generate_password_hash(admin_pass), existing['id'])
            )
            conn.commit()
            print(f"✓ Admin user updated to {admin_email}")
    else:
        create_user(admin_user, admin_email, admin_pass, is_admin=True)
        print(f"✓ Admin user created: {admin_email}")
    conn.close()

def login_required(f):
    """Decorator to require login."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    """Decorator to require admin access."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.url))
        user = get_user_by_id(session['user_id'])
        if not user or not user.get('is_admin'):
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

# ── Routes ──────────────────────────────────────

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        confirm = request.form.get('confirm', '').strip()
        error = None

        if not username or not email or not password:
            error = 'Username, email, and password are required.'
        elif password != confirm:
            error = 'Passwords do not match.'
        elif len(password) < 6:
            error = 'Password must be at least 6 characters.'
        else:
            user_id = create_user(username, email, password, is_admin=False)
            if user_id:
                session['user_id'] = user_id
                session['username'] = username
                session['email'] = email
                return redirect(url_for('home'))
            else:
                error = 'Username or email already registered.'

        return render_template('register.html', error=error, username=username, email=email)

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        identifier = request.form.get('identifier', '').strip()
        password = request.form.get('password', '').strip()
        error = None

        user = verify_user(identifier, password)
        if user:
            session['user_id'] = user['id']
            session['username'] = user.get('username')
            session['email'] = user.get('email')
            session['is_admin'] = user.get('is_admin', 0)
            if user.get('is_admin'):
                return redirect(url_for('admin'))
            next_url = request.args.get('next')
            if next_url and next_url.startswith('/'):
                return redirect(next_url)
            return redirect(url_for('home'))
        else:
            error = 'Invalid username/email or password.'

        return render_template('login.html', error=error, identifier=identifier)

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))


@app.route('/')
def home():
    conn = get_db()
    total_dest = conn.execute('SELECT COUNT(*) FROM destinations').fetchone()[0]
    categories = conn.execute("SELECT COUNT(DISTINCT category) FROM destinations").fetchone()[0]
    featured = conn.execute(
        "SELECT * FROM destinations WHERE is_featured=1 ORDER BY rating DESC LIMIT 6"
    ).fetchall()
    featured = [enrich_destination(r) for r in featured]
    cat_counts = conn.execute(
        "SELECT category, COUNT(*) as cnt FROM destinations GROUP BY category"
    ).fetchall()
    hidden_gems_count = conn.execute(
        "SELECT COUNT(*) FROM destinations WHERE is_hidden_gem=1"
    ).fetchone()[0]
    conn.close()
    return render_template('index.html',
                           featured=featured,
                           total_dest=total_dest,
                           categories=categories,
                           cat_counts=cat_counts,
                           hidden_gems_count=hidden_gems_count,
                           fun_fact=random.choice(KENYA_FUN_FACTS),
                           regions=KENYA_REGIONS)


@app.route('/discover')
def discover():
    vibe = request.args.get('vibe', '')
    category = request.args.get('category', '')
    region = request.args.get('region', '')
    budget = request.args.get('budget', '')
    search_q = request.args.get('q', '')
    hidden_gems = request.args.get('hidden_gems', '')

    conn = get_db()
    sql = 'SELECT * FROM destinations WHERE 1=1'
    params = []

    vibe_map = {
        'Adventure': ['Adventure', 'Mountain'],
        'Serene': ['Beach', 'Lake'],
        'Cultural': ['Cultural'],
        'Safari': ['Safari'],
        'Family': ['Adventure', 'Cultural', 'Safari'],
    }

    if vibe and vibe in vibe_map:
        cats = vibe_map[vibe]
        sql += f" AND category IN ({','.join('?'*len(cats))})"
        params.extend(cats)
    elif category:
        sql += ' AND category = ?'
        params.append(category)

    if region:
        sql += ' AND (region LIKE ? OR county LIKE ?)'
        params.extend([f'%{region}%', f'%{region}%'])

    if budget == 'Budget':
        sql += ' AND (price_level IS NULL OR price_level <= 2)'
    elif budget == 'Mid-Range':
        sql += ' AND (price_level IS NULL OR price_level BETWEEN 2 AND 3)'
    elif budget == 'Luxury':
        sql += ' AND price_level >= 3'

    if search_q:
        sql += ' AND (name LIKE ? OR description LIKE ? OR county LIKE ?)'
        params.extend([f'%{search_q}%', f'%{search_q}%', f'%{search_q}%'])

    if hidden_gems == '1':
        sql += ' AND is_hidden_gem = 1'

    sql += ' ORDER BY is_hidden_gem DESC, rating DESC'
    rows = conn.execute(sql, params).fetchall()
    destinations = [enrich_destination(r) for r in rows]

    all_categories = conn.execute(
        "SELECT DISTINCT category FROM destinations ORDER BY category"
    ).fetchall()
    all_categories = [r['category'] for r in all_categories]
    conn.close()

    log_search(search_q or vibe or category, {
        'vibe': vibe, 'category': category, 'region': region, 'budget': budget
    }, len(destinations))

    return render_template('discover.html',
                           destinations=destinations,
                           all_categories=all_categories,
                           active_vibe=vibe,
                           active_category=category,
                           search_q=search_q,
                           region=region,
                           budget=budget,
                           hidden_gems=hidden_gems,
                           total=len(destinations),
                           regions=KENYA_REGIONS)


@app.route('/destination/<place_id>')
def destination_detail(place_id):
    conn = get_db()
    dest = conn.execute(
        'SELECT * FROM destinations WHERE place_id = ?', (place_id,)
    ).fetchone()

    if not dest:
        if GOOGLE_API_KEY and place_id.startswith('Ch'):
            details = fetch_place_details(place_id)
            if details:
                conn.close()
                dest_dict = _api_details_to_dict(details)
                return render_template('detail.html', dest=dest_dict,
                                       google_maps_key=GOOGLE_API_KEY,
                                       fun_fact=random.choice(KENYA_FUN_FACTS))
        conn.close()
        abort(404)

    conn.execute(
        'INSERT INTO destination_clicks (place_id, session_id) VALUES (?, ?)',
        (place_id, get_session_id())
    )
    conn.execute(
        'UPDATE destinations SET click_count = click_count + 1 WHERE place_id = ?',
        (place_id,)
    )
    conn.commit()

    related = conn.execute(
        '''SELECT * FROM destinations WHERE category = ? AND place_id != ?
           ORDER BY rating DESC LIMIT 4''',
        (dest['category'], place_id)
    ).fetchall()
    related = [enrich_destination(r) for r in related]

    reviews = get_place_reviews(place_id)
    user_review = None
    is_fav = False
    if 'user_id' in session:
        user_review = get_user_review(session['user_id'], place_id)
        is_fav = is_favorite(session['user_id'], place_id)

    conn.close()
    dest = enrich_destination(dest)
    return render_template('detail.html', dest=dest,
                           related=related,
                           reviews=reviews,
                           user_review=user_review,
                           is_favorite=is_fav,
                           google_maps_key=GOOGLE_API_KEY,
                           fun_fact=random.choice(KENYA_FUN_FACTS))


@app.route('/saved')
@login_required
def saved():
    favorites = get_user_favorites(session['user_id'])
    reviews = get_user_reviews(session['user_id'])
    return render_template('saved.html', favorites=favorites, reviews=reviews)


@app.route('/favorite/<place_id>', methods=['POST'])
@login_required
def favorite_place(place_id):
    action = request.form.get('action', 'add')
    if action == 'remove':
        remove_favorite(session['user_id'], place_id)
        return jsonify({'success': True, 'favorite': False})
    add_favorite(session['user_id'], place_id)
    return jsonify({'success': True, 'favorite': True})


@app.route('/review/<place_id>', methods=['POST'])
@login_required
def submit_review(place_id):
    rating = request.form.get('rating', type=int)
    comment = request.form.get('comment', '').strip()
    if not rating or rating < 1 or rating > 5:
        return redirect(url_for('destination_detail', place_id=place_id))
    add_review(session['user_id'], place_id, rating, comment)
    return redirect(url_for('destination_detail', place_id=place_id))


@app.route('/map')
def explore_map():
    conn = get_db()
    all_destinations = conn.execute(
        '''SELECT place_id, name, category, lat, lng, rating,
                  is_hidden_gem, county, user_ratings_total, description
           FROM destinations WHERE lat IS NOT NULL AND lng IS NOT NULL'''
    ).fetchall()
    conn.close()
    destinations_json = json.dumps([dict(d) for d in all_destinations])
    return render_template('map.html',
                           destinations_json=destinations_json,
                           google_maps_key=GOOGLE_API_KEY)


@app.route('/admin')
@admin_required
def admin():
    conn = get_db()
    trending = conn.execute('''
        SELECT d.*, COUNT(dc.id) as click_total
        FROM destinations d
        LEFT JOIN destination_clicks dc ON d.place_id = dc.place_id
        WHERE d.is_hidden_gem = 1
        GROUP BY d.place_id
        ORDER BY click_total DESC, d.rating DESC LIMIT 10
    ''').fetchall()
    trending = [enrich_destination(r) for r in trending]

    hidden_gems = conn.execute('''
        SELECT * FROM destinations WHERE is_hidden_gem = 1
        ORDER BY rating DESC, user_ratings_total ASC LIMIT 10
    ''').fetchall()
    hidden_gems = [enrich_destination(r) for r in hidden_gems]

    recent_searches = conn.execute(
        'SELECT * FROM search_logs ORDER BY created_at DESC LIMIT 20'
    ).fetchall()

    stats = {
        'total_destinations': conn.execute('SELECT COUNT(*) FROM destinations').fetchone()[0],
        'hidden_gems': conn.execute('SELECT COUNT(*) FROM destinations WHERE is_hidden_gem=1').fetchone()[0],
        'total_searches': conn.execute('SELECT COUNT(*) FROM search_logs').fetchone()[0],
        'total_clicks': conn.execute('SELECT COUNT(*) FROM destination_clicks').fetchone()[0],
        'total_users': conn.execute('SELECT COUNT(*) FROM users').fetchone()[0],
    }
    cat_stats = conn.execute('''
        SELECT category, COUNT(*) as total, SUM(is_hidden_gem) as gems,
               ROUND(AVG(rating), 2) as avg_rating
        FROM destinations GROUP BY category ORDER BY total DESC
    ''').fetchall()
    
    # Get all users for management
    users = get_all_users()
    
    conn.close()
    return render_template('admin.html', trending=trending,
                           hidden_gems=hidden_gems,
                           recent_searches=recent_searches,
                           stats=stats, cat_stats=cat_stats, users=users)


@app.route('/about')
def about():
    return render_template('about.html')


# ── API ──────────────────────────────────────────

@app.route('/api/search')
def api_search():
    q = request.args.get('q', '')
    if not q:
        return jsonify([])
    conn = get_db()
    rows = conn.execute(
        '''SELECT place_id, name, county, category, rating, is_hidden_gem
           FROM destinations WHERE name LIKE ? OR county LIKE ? OR region LIKE ?
           ORDER BY rating DESC LIMIT 8''',
        (f'%{q}%', f'%{q}%', f'%{q}%')
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route('/api/destinations')
def api_destinations():
    conn = get_db()
    rows = conn.execute(
        '''SELECT place_id, name, category, lat, lng, rating, is_hidden_gem,
                  county, user_ratings_total, description
           FROM destinations WHERE lat IS NOT NULL AND lng IS NOT NULL'''
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route('/api/destination/<place_id>')
def api_destination_detail(place_id):
    conn = get_db()
    dest = conn.execute('SELECT * FROM destinations WHERE place_id = ?', (place_id,)).fetchone()
    conn.close()
    if not dest:
        return jsonify({'error': 'not found'}), 404
    return jsonify(enrich_destination(dest))


@app.route('/api/nearby')
def api_nearby():
    lat = request.args.get('lat', type=float)
    lng = request.args.get('lng', type=float)
    place_type = request.args.get('type', 'lodging')
    if not lat or not lng:
        return jsonify({'error': 'lat/lng required'}), 400
    if GOOGLE_API_KEY:
        results = fetch_nearby_places(lat, lng, place_type, GOOGLE_API_KEY)
        return jsonify({'results': results, 'source': 'google'})
    return jsonify({'results': [], 'source': 'no_api_key',
                    'message': 'Add GOOGLE_PLACES_API_KEY to .env for live nearby data'})


@app.route('/api/fun-fact')
def api_fun_fact():
    return jsonify({'fact': random.choice(KENYA_FUN_FACTS)})


@app.route('/api/sync-places')
def api_sync_places():
    if not GOOGLE_API_KEY:
        return jsonify({'error': 'No API key configured', 'count': 0})
    total = 0
    for category, queries in {
        'Safari': ['wildlife safari Kenya'],
        'Beach': ['beach Kenya coast'],
        'Mountain': ['mountain hiking Kenya'],
        'Lake': ['lake Kenya'],
        'Adventure': ['adventure Kenya'],
        'Cultural': ['cultural heritage Kenya'],
    }.items():
        for q in queries:
            total += sync_places_to_db(q, category)
    return jsonify({'synced': total})


@app.route('/api/admin/delete-user/<int:user_id>', methods=['POST'])
@admin_required
def api_delete_user(user_id):
    """Delete a user (admin only)."""
    # Prevent admin from deleting themselves
    if user_id == session.get('user_id'):
        return jsonify({'error': 'Cannot delete yourself'}), 400
    delete_user(user_id)
    return jsonify({'success': True})


def _api_details_to_dict(details):
    photos = details.get('photos', [])
    photo_ref = photos[0].get('photo_reference') if photos else None
    rating = details.get('rating')
    user_ratings_total = details.get('user_ratings_total', 0)
    geometry = details.get('geometry', {}).get('location', {})
    return {
        'place_id': details.get('place_id'),
        'name': details.get('name'),
        'description': details.get('editorial_summary', {}).get('overview', ''),
        'address': details.get('formatted_address', ''),
        'county': '', 'category': 'Safari',
        'rating': rating, 'user_ratings_total': user_ratings_total,
        'is_hidden_gem': 1 if is_hidden_gem(rating, user_ratings_total) else 0,
        'is_featured': 0,
        'lat': geometry.get('lat'), 'lng': geometry.get('lng'),
        'photo_reference': photo_ref,
        'image_url': get_photo_url(photo_ref) if photo_ref else get_fallback_image('Safari'),
        'website': details.get('website', ''),
        'phone': details.get('formatted_phone_number', ''),
        'price_level': details.get('price_level'),
        'opening_hours': ', '.join(details.get('opening_hours', {}).get('weekday_text', [])),
        'click_count': 0,
    }


@app.template_filter('star_display')
def star_display(rating):
    if not rating:
        return '—'
    full = int(rating)
    half = 1 if (rating - full) >= 0.5 else 0
    empty = 5 - full - half
    return '★' * full + ('½' if half else '') + '☆' * empty

@app.template_filter('price_display')
def price_display(level):
    if not level:
        return 'Bure / Bei Ndogo'
    labels = {
        1: 'Ksh chini ya 3,000',
        2: 'Ksh 3,000 – 8,000',
        3: 'Ksh 8,000 – 20,000',
        4: 'Ksh 20,000+'
    }
    return labels.get(level, '')

@app.context_processor
def inject_globals():
    return {'app_name': 'Tembea Kenya', 'tagline': 'Discover the Magic'}


@app.route('/api/status')
def api_status():
    has_key = bool(GOOGLE_API_KEY)
    status = {
        'google_places_key_set': has_key,
        'key_preview': (GOOGLE_API_KEY[:8] + '...' + GOOGLE_API_KEY[-4:]) if has_key else None,
        'features': {
            'destination_photos': has_key,
            'nearby_hotels': has_key,
            'nearby_restaurants': has_key,
            'nearby_supermarkets': has_key,
            'sync_new_destinations': has_key,
            'hidden_gems_algorithm': True,
            'interactive_map': True,
            'fun_facts': True,
        }
    }
    if has_key:
        try:
            import requests as req
            test = req.get(
                'https://maps.googleapis.com/maps/api/place/textsearch/json',
                params={'query': 'Nairobi Kenya', 'key': GOOGLE_API_KEY},
                timeout=5
            )
            data = test.json()
            api_ok = data.get('status') in ('OK', 'ZERO_RESULTS')
            status['api_live_test'] = 'ok' if api_ok else 'error'
            status['api_error'] = data.get('error_message', '') if not api_ok else ''
        except Exception as e:
            status['api_live_test'] = 'unreachable'
            status['api_error'] = str(e)
    else:
        status['api_live_test'] = 'no_key'
        status['api_error'] = 'Add GOOGLE_PLACES_API_KEY to your .env file'
    return jsonify(status)


if __name__ == '__main__':
    init_db()
    seed_fallback_data()
    init_admin()
    app.run(debug=True, port=5000)
