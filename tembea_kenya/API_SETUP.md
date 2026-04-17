# Tembea Kenya — API Keys Setup Guide

## 1. Google Places API Key (required for photos, more destinations, nearby places)

This single API key unlocks 4 features at once:
- **Real photos** for every place (instead of Unsplash fallbacks)
- **Sync 100+ destinations** from Google's database
- **Nearby hotels, restaurants, supermarkets** on each destination page
- **Search by place_id** for any Google Maps location

### Steps:
1. Go to https://console.cloud.google.com
2. Create a new project (or select existing)
3. Go to **APIs & Services → Library**
4. Enable these APIs:
   - **Places API** ← most important
   - **Maps JavaScript API** (for map embed on detail pages)
5. Go to **APIs & Services → Credentials → Create Credentials → API Key**
6. Copy the key
7. In your project folder, create a `.env` file:
   ```
   GOOGLE_PLACES_API_KEY=AIza...your_key_here
   SECRET_KEY=some-random-secret
   ```
8. Restart the app: `python app.py`
9. Go to http://localhost:5000/admin and click **"Sync from Google Places"**
   - This will pull 100+ real Kenya destinations with real photos

### Billing note:
Google gives $200/month free credit. For a personal project, this is more than enough.
- Places API: ~$17 per 1,000 requests
- Photo API: ~$7 per 1,000 requests
- You won't hit $200/month with normal usage

---

## 2. Automatically correct photos for every place

When you add `GOOGLE_PLACES_API_KEY` to your `.env`, every destination will automatically
show its own real Google Maps photo. No manual work needed.

The app does this:
1. Stores the `photo_reference` from Google's API in the database
2. Generates the photo URL dynamically: `maps.googleapis.com/maps/api/place/photo?...`

If a place has no API photo, it falls back to a curated Unsplash photo by category.

---

## 3. Quick start with your API key

```bash
# 1. Add your key
echo "GOOGLE_PLACES_API_KEY=AIza...yourkey" > .env
echo "SECRET_KEY=tembea-secret-2026" >> .env

# 2. Start the app
python app.py

# 3. Sync destinations from Google
curl http://localhost:5000/api/sync-places
```

That's it. Refresh the site and you'll have 100+ destinations with real photos.
