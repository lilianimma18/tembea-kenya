import requests
import os
from database import get_db
from dotenv import load_dotenv

load_dotenv()

GOOGLE_API_KEY = os.environ.get('GOOGLE_PLACES_API_KEY', '')

# Search radius configuration (in km, converted to meters for API)
HOTEL_RADIUS = int(os.environ.get('HOTEL_RADIUS', '5')) * 1000
RESTAURANT_RADIUS = int(os.environ.get('RESTAURANT_RADIUS', '5')) * 1000
SUPERMARKET_RADIUS = int(os.environ.get('SUPERMARKET_RADIUS', '3')) * 1000
DEFAULT_RADIUS = int(os.environ.get('DEFAULT_RADIUS', '5')) * 1000

HIDDEN_GEM_MAX_REVIEWS = 400
HIDDEN_GEM_MIN_RATING = 4.2

CATEGORY_QUERIES = {
    'Safari': ['safari park Kenya', 'wildlife reserve Kenya', 'national park Kenya'],
    'Beach': ['beach Kenya coast', 'marine park Kenya'],
    'Mountain': ['mountain Kenya hiking', 'hills Kenya'],
    'Lake': ['lake Kenya', 'freshwater Kenya'],
    'Adventure': ['adventure tourism Kenya', 'hiking Kenya', 'gorge Kenya'],
    'Cultural': ['cultural site Kenya', 'heritage Kenya', 'museum Kenya'],
}

# Google Places API URLs
PLACES_TEXT_SEARCH_URL = 'https://maps.googleapis.com/maps/api/place/textsearch/json'
PLACES_DETAILS_URL = 'https://maps.googleapis.com/maps/api/place/details/json'
PLACES_NEARBY_URL = 'https://maps.googleapis.com/maps/api/place/nearbysearch/json'
PLACES_PHOTO_URL = 'https://maps.googleapis.com/maps/api/place/photo'

def get_radius_for_type(place_type):
    """Get the search radius in meters for a place type."""
    type_lower = place_type.lower()
    if 'hotel' in type_lower or 'lodging' in type_lower:
        return HOTEL_RADIUS
    elif 'restaurant' in type_lower or 'food' in type_lower:
        return RESTAURANT_RADIUS
    elif 'supermarket' in type_lower or 'grocery' in type_lower:
        return SUPERMARKET_RADIUS
    return DEFAULT_RADIUS

def get_photo_url(photo_reference, max_width=800):
    if not photo_reference or not GOOGLE_API_KEY:
        return None
    return (f"{PLACES_PHOTO_URL}?maxwidth={max_width}"
            f"&photoreference={photo_reference}&key={GOOGLE_API_KEY}")

def is_hidden_gem(rating, user_ratings_total):
    if rating is None or user_ratings_total is None:
        return False
    return (user_ratings_total < HIDDEN_GEM_MAX_REVIEWS and rating > HIDDEN_GEM_MIN_RATING)

def fetch_places_from_api(query, page_token=None):
    if not GOOGLE_API_KEY:
        return None, None
    params = {'query': query, 'key': GOOGLE_API_KEY, 'region': 'ke', 'language': 'en'}
    if page_token:
        params['pagetoken'] = page_token
    try:
        response = requests.get(PLACES_TEXT_SEARCH_URL, params=params, timeout=10)
        data = response.json()
        if data.get('status') in ('OK', 'ZERO_RESULTS'):
            return data.get('results', []), data.get('next_page_token')
        return None, None
    except Exception as e:
        print(f"API error: {e}")
        return None, None

def fetch_place_details(place_id):
    if not GOOGLE_API_KEY:
        return None
    params = {
        'place_id': place_id,
        'key': GOOGLE_API_KEY,
        'fields': ('place_id,name,formatted_address,geometry,rating,'
                   'user_ratings_total,photos,website,formatted_phone_number,'
                   'opening_hours,price_level,editorial_summary,types,url'),
    }
    try:
        response = requests.get(PLACES_DETAILS_URL, params=params, timeout=10)
        data = response.json()
        if data.get('status') == 'OK':
            return data.get('result', {})
        return None
    except Exception as e:
        print(f"Details API error: {e}")
        return None

def fetch_nearby_places(lat, lng, place_type, api_key, radius=None):
    """Fetch nearby places of a given type using Google Places Nearby Search.
    
    Args:
        lat, lng: Coordinates
        place_type: Type of place (hotel, restaurant, supermarket, etc.)
        api_key: Google API key
        radius: Search radius in meters. If None, uses config-based radius for place_type.
    """
    if radius is None:
        radius = get_radius_for_type(place_type)
    
    params = {
        'location': f'{lat},{lng}',
        'radius': radius,
        'type': place_type,
        'key': api_key,
    }
    try:
        response = requests.get(PLACES_NEARBY_URL, params=params, timeout=10)
        data = response.json()
        if data.get('status') in ('OK', 'ZERO_RESULTS'):
            results = data.get('results', [])[:6]
            out = []
            for r in results:
                photos = r.get('photos', [])
                out.append({
                    'place_id': r.get('place_id'),
                    'name': r.get('name'),
                    'vicinity': r.get('vicinity'),
                    'rating': r.get('rating'),
                    'user_ratings_total': r.get('user_ratings_total', 0),
                    'price_level': r.get('price_level'),
                    'lat': r.get('geometry', {}).get('location', {}).get('lat'),
                    'lng': r.get('geometry', {}).get('location', {}).get('lng'),
                    'photo_url': get_photo_url(photos[0]['photo_reference'], 400) if photos else None,
                    'open_now': r.get('opening_hours', {}).get('open_now'),
                })
            return out
        return []
    except Exception as e:
        print(f"Nearby API error: {e}")
        return []

def infer_category(types):
    type_map = {
        'Safari': ['zoo', 'natural_feature', 'park', 'campground'],
        'Beach': ['beach', 'natural_feature'],
        'Mountain': ['mountain', 'natural_feature', 'hiking_area'],
        'Lake': ['lake', 'natural_feature'],
        'Adventure': ['campground', 'park', 'point_of_interest'],
        'Cultural': ['museum', 'tourist_attraction', 'art_gallery', 'church',
                     'mosque', 'hindu_temple', 'place_of_worship'],
    }
    if not types:
        return 'Safari'
    for category, keywords in type_map.items():
        if any(t in keywords for t in types):
            return category
    return 'Safari'

def sync_places_to_db(query, category='Safari'):
    results, _ = fetch_places_from_api(query)
    if not results:
        return 0
    conn = get_db()
    cursor = conn.cursor()
    count = 0
    for place in results:
        place_id = place.get('place_id')
        if not place_id:
            continue
        name = place.get('name', '')
        rating = place.get('rating')
        user_ratings_total = place.get('user_ratings_total', 0)
        geometry = place.get('geometry', {}).get('location', {})
        lat = geometry.get('lat')
        lng = geometry.get('lng')
        address = place.get('formatted_address', '')
        types = place.get('types', [])
        photos = place.get('photos', [])
        photo_ref = photos[0].get('photo_reference') if photos else None
        hidden_gem = 1 if is_hidden_gem(rating, user_ratings_total) else 0
        inferred_cat = infer_category(types) if not category else category
        county = ''
        if 'County' in address:
            parts = address.split(',')
            for part in parts:
                if 'County' in part:
                    county = part.strip()
                    break
        cursor.execute('''
            INSERT OR REPLACE INTO destinations
            (place_id, name, region, county, category, rating, user_ratings_total,
             is_hidden_gem, lat, lng, photo_reference, address)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (place_id, name, 'Kenya', county, inferred_cat, rating,
              user_ratings_total, hidden_gem, lat, lng, photo_ref, address))
        count += 1
    conn.commit()
    conn.close()
    return count

def get_recommendations(budget=None, interests=None, region=None, vibe=None, limit=12):
    conn = get_db()
    query = 'SELECT * FROM destinations WHERE 1=1'
    params = []
    vibe_category_map = {
        'Adventure': ['Adventure', 'Mountain'],
        'Serene': ['Beach', 'Lake'],
        'Cultural': ['Cultural'],
        'Safari': ['Safari'],
    }
    if vibe and vibe in vibe_category_map:
        cats = vibe_category_map[vibe]
        placeholders = ','.join('?' * len(cats))
        query += f' AND category IN ({placeholders})'
        params.extend(cats)
    if interests:
        if isinstance(interests, str):
            interests = [interests]
        placeholders = ','.join('?' * len(interests))
        query += f' AND category IN ({placeholders})'
        params.extend(interests)
    if region:
        query += ' AND (region LIKE ? OR county LIKE ?)'
        params.extend([f'%{region}%', f'%{region}%'])
    budget_map = {'budget': 1, 'mid-range': 2, 'luxury': 3, 'ultra-luxury': 4}
    if budget and budget.lower() in budget_map:
        max_price = budget_map[budget.lower()]
        query += ' AND (price_level IS NULL OR price_level <= ?)'
        params.append(max_price)
    query += ' ORDER BY is_hidden_gem DESC, rating DESC, user_ratings_total ASC'
    query += f' LIMIT {limit}'
    cursor = conn.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    results = []
    for row in rows:
        d = dict(row)
        if d.get('photo_reference'):
            d['image_url'] = get_photo_url(d['photo_reference'])
        else:
            d['image_url'] = get_fallback_image(d['category'], d['name'])
        results.append(d)
    return results

def get_fallback_image(category, name=''):
    import hashlib
    unsplash_ids = {
        'Safari': [
            'photo-1547471080-7cc2caa01a7e',
            'photo-1516426122078-c23e76319801',
            'photo-1504173010664-32509aeebb62',
        ],
        'Beach': [
            'photo-1506953823976-52e1fdc0149a',
            'photo-1559827260-dc66d52bef19',
            'photo-1544551763-46a013bb70d5',
        ],
        'Mountain': [
            'photo-1464822759023-fed622ff2c3b',
            'photo-1506905925346-21bda4d32df4',
        ],
        'Lake': [
            'photo-1501630834273-4b5604d2ee31',
            'photo-1439066615861-d1af74d74000',
        ],
        'Adventure': [
            'photo-1551632811-561732d1e306',
            'photo-1533130061792-64b345e4a833',
        ],
        'Cultural': [
            'photo-1578662996442-48f60103fc96',
            'photo-1523805009345-7448845a9e53',
        ],
    }
    hash_val = int(hashlib.md5(name.encode()).hexdigest(), 16)
    images = unsplash_ids.get(category, unsplash_ids['Safari'])
    selected = images[hash_val % len(images)]
    return f'https://images.unsplash.com/{selected}?auto=format&fit=crop&w=800&q=80'
