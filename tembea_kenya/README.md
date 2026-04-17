# 🇰🇪 Tembea Kenya — Travel Discovery App

**"Tembea" means "travel" in Swahili**

A data-driven Flask web application that discovers hidden tourism gems in Kenya using the Google Places API, with an intelligent Hidden Gem algorithm, smart recommendations, and an admin analytics dashboard.

---

## 🚀 Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure environment
```bash
cp .env.example .env
# Edit .env and add your Google Places API key
```

### 3. Initialize and seed the database
```bash
python database.py
```

### 4. Run the app
```bash
python app.py
```

Open **http://localhost:5000** in your browser.

---

## 🗄️ Database Schema

The SQLite database (`tembea_kenya.db`) contains:

| Table | Purpose |
|-------|---------|
| `destinations` | All Kenya destinations with ratings, coordinates, category, hidden gem flag |
| `user_preferences` | User search sessions with budget/interest/region filters |
| `search_logs` | Every search query with filters and result count |
| `destination_clicks` | Click tracking for admin analytics |

---

## 💎 Hidden Gem Algorithm

A destination is flagged as a **Hidden Gem** if:
- `user_ratings_total < 100` (fewer than 100 reviews)
- `rating > 4.2` (highly rated)

This surfaces places beloved by locals but undiscovered by tourists.

---

## 🔑 Google Places API Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Enable **Places API (New)** or **Places API**
3. Create an API key and add it to `.env`:
   ```
   GOOGLE_PLACES_API_KEY=AIza...
   ```
4. Visit the Admin Dashboard → click **"Sync from Google Places"** to pull live data

**Without an API key:** The app works fully with 18 seeded Kenya destinations.

---

## 📄 Pages

| URL | Description |
|-----|-------------|
| `/` | Home — hero, vibe filters, featured destinations |
| `/discover` | Destination grid with category/vibe/search filters |
| `/destination/<place_id>` | Dynamic detail page with map embed |
| `/admin` | Analytics dashboard — trending hidden gems, click stats |
| `/about` | About the project |

---

## 🌐 API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /api/search?q=...` | Live search autocomplete |
| `GET /api/recommendations` | Filtered recommendations |
| `GET /api/sync-places` | Sync from Google Places API (requires key) |

---

## 🗂️ Project Structure

```
tembea_kenya/
├── app.py              # Flask app, routes, template filters
├── database.py         # SQLite schema + seed data
├── requirements.txt
├── .env.example
├── services/
│   └── places_service.py   # Google Places API + recommendation engine
├── static/
│   ├── css/style.css
│   └── js/main.js
└── templates/
    ├── base.html       # Navbar + footer layout
    ├── index.html      # Home page
    ├── discover.html   # Destinations grid
    ├── detail.html     # Destination detail + map
    ├── admin.html      # Admin dashboard
    └── about.html      # About page
```

---

## 🎨 Design

- **Font:** Playfair Display (headings) + DM Sans (body)
- **Palette:** Warm cream `#F5F0E8`, Amber `#E8960C`, Forest green `#2D5016`
- **Inspired by:** The Tembea Kenya screenshots — exact UI replica

---

Made with ❤️ for Kenya 🇰🇪
