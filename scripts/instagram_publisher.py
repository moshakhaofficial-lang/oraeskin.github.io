#!/usr/bin/env python3
"""
OraeSkin Multi-Channel Social Automation Engine (Buffer API)
------------------------------------------------------------
Automatically queues products and skincare guides to:
  📸 Instagram (@oraeskincosmetics)
  🐦 Twitter / X (@OraeSkin)
  📘 Facebook (OraeSkin page)
  📌 Pinterest (@OraeSkinCosmetics)

* With full deduplication: never repeats a product or blog post
  until the entire catalog / library has completed a rotation!

Usage:
  # Post next unposted product to ALL channels
  python3 scripts/instagram_publisher.py --buffer-random

  # Post next unposted blog guide to ALL channels
  python3 scripts/instagram_publisher.py --buffer-random-blog

  # View publishing history & unposted counts
  python3 scripts/instagram_publisher.py --history

  # Post a specific product to ALL channels
  python3 scripts/instagram_publisher.py --buffer <product_id>

  # Post a specific blog to ALL channels
  python3 scripts/instagram_publisher.py --buffer-blog <blog_slug>

  # Post to a single specific channel only
  python3 scripts/instagram_publisher.py --buffer <product_id> --channel instagram
  python3 scripts/instagram_publisher.py --buffer <product_id> --channel twitter

  # Build a Reel for the next product without one and queue it to Instagram + Facebook
  python3 scripts/instagram_publisher.py --buffer-reel-random
  python3 scripts/instagram_publisher.py --buffer-reel <product_id> [--channel instagram]

  # Lists
  python3 scripts/instagram_publisher.py --list
  python3 scripts/instagram_publisher.py --list-blogs
  python3 scripts/instagram_publisher.py --buffer-channels
"""

import os, sys, re, glob, json, random, ssl, datetime, urllib.request, urllib.parse

HISTORY_FILE = os.path.join(os.path.dirname(__file__), 'published_history.json')

def load_dotenv():
    # Automatically load .env file from project root if it exists
    env_path = os.path.join(os.path.dirname(__file__), '..', '.env')
    if os.path.exists(env_path):
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    k, v = line.split('=', 1)
                    k = k.strip()
                    v = v.strip().strip("'").strip('"')
                    if k and k not in os.environ:
                        os.environ[k] = v

load_dotenv()

try:
    import certifi
    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except Exception:
    SSL_CONTEXT = ssl._create_unverified_context()

# 3-4 specific hashtags per post: Instagram now caps posts at 5 and favours relevant tags.
HASHTAG_SETS = {
    'general': '#IndianSkincare #SkincareIndia #SkincareTips',
    'sunscreens': '#SunscreenIndia #NoWhiteCast #SPF50 #IndianSkincare',
    'serums': '#SerumIndia #DarkSpots #Niacinamide #IndianSkincare',
    'anti-aging': '#RetinolIndia #AntiAgingSkincare #IndianSkincare',
    'cleansers': '#FaceWashIndia #OilySkinCare #IndianSkincare',
    'moisturizers': '#MoisturizerIndia #SkinBarrier #IndianSkincare',
    'body-care': '#BodyCareIndia #BodyLotion #IndianSkincare',
    'eye-care': '#DarkCircles #UnderEyeCare #IndianSkincare',
    'lip-care': '#LipCare #LipBalm #IndianSkincare',
    'spot-treatments': '#AcneCare #PimplePatch #IndianSkincare',
    'toners': '#ExfoliatingToner #SalicylicAcid #IndianSkincare',
    'tan': '#TanRemoval #DeTan #IndianSkincare',
    'hair-tools': '#HairStyling #HairStraightener #HairDryer',
    'tools': '#SkincareTools #IndianSkincare',
}

# Blog categories are free text; map them to a hashtag set by keyword.
BLOG_TAG_RULES = [
    ('hair', 'hair-tools'), ('sun', 'sunscreens'), ('tan', 'tan'), ('acne', 'spot-treatments'),
    ('spot', 'spot-treatments'), ('retin', 'anti-aging'), ('aging', 'anti-aging'), ('eye', 'eye-care'),
    ('lip', 'lip-care'), ('body', 'body-care'), ('toner', 'toners'), ('exfol', 'toners'),
    ('cleans', 'cleansers'), ('moistur', 'moisturizers'), ('barrier', 'moisturizers'),
    ('hydrat', 'moisturizers'), ('serum', 'serums'), ('pigment', 'serums'), ('tool', 'tools'),
]

def blog_hashtags(category):
    c = category.lower()
    for kw, key in BLOG_TAG_RULES:
        if kw in c:
            return HASHTAG_SETS[key]
    return HASHTAG_SETS['general']

# ==============================================================================
# HISTORY & DEDUPLICATION ENGINE
# ==============================================================================

def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return {
                    'published_products': set(data.get('published_products', [])),
                    'published_blogs': set(data.get('published_blogs', [])),
                    'published_reels': set(data.get('published_reels', [])),
                    'history': data.get('history', [])
                }
        except Exception as e:
            print(f"⚠️ Could not load history file: {e}. Starting fresh.")
    return {'published_products': set(), 'published_blogs': set(), 'published_reels': set(), 'history': []}

def save_history(history_data):
    try:
        serializable = {
            'published_products': sorted(list(history_data['published_products'])),
            'published_blogs': sorted(list(history_data['published_blogs'])),
            'published_reels': sorted(list(history_data.get('published_reels', set()))),
            'history': history_data['history'][-100:] # Keep last 100 entries
        }
        with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
            json.dump(serializable, f, indent=2)
    except Exception as e:
        print(f"❌ Error saving history: {e}")

def get_next_unposted_product(products, history_data):
    posted_ids = history_data['published_products']
    available = [p for p in products if p['id'] not in posted_ids]
    
    if not available:
        print("🔄 All 36 catalog products have been posted! Resetting rotation cycle...")
        history_data['published_products'] = set()
        available = products
        
    # Pick a random unposted product for variety
    chosen = random.choice(available)
    return chosen

def get_next_unposted_blog(blogs, history_data):
    posted_slugs = history_data['published_blogs']
    available = [b for b in blogs if b['slug'] not in posted_slugs]
    
    if not available:
        print("🔄 All 109 blog guides have been posted! Resetting rotation cycle...")
        history_data['published_blogs'] = set()
        available = blogs
        
    chosen = random.choice(available)
    return chosen

# ==============================================================================
# DATA LOADERS
# ==============================================================================

def load_products():
    with open('src/data/products.ts', 'r', encoding='utf-8') as f:
        text = f.read()
    products = []
    blocks = text.split('"id": "')
    for b in blocks[1:]:
        pid = b.split('"')[0]
        name = re.search(r'"name":\s*"([^"]+)"', b)
        brand = re.search(r'"brand":\s*"([^"]+)"', b)
        cat = re.search(r'"category":\s*"([^"]+)"', b)
        asin = re.search(r'"asin":\s*"([^"]+)"', b)
        img = re.search(r'"image":\s*"([^"]+)"', b)
        badge = re.search(r'"badge":\s*"([^"]+)"', b)
        summary = re.search(r'"summary":\s*"([^"]+)"', b)
        verdict = re.search(r'"verdict":\s*"([^"]+)"', b)
        products.append({
            'id': pid,
            'name': name.group(1) if name else '',
            'brand': brand.group(1) if brand else '',
            'category': cat.group(1) if cat else 'general',
            'asin': asin.group(1) if asin else '',
            'image': img.group(1) if img else '',
            'badge': badge.group(1) if badge else 'Top Pick',
            'summary': summary.group(1) if summary else '',
            'verdict': verdict.group(1) if verdict else ''
        })
    return products

def load_blog_posts():
    posts = []
    for f in glob.glob('src/pages/blog/*.md'):
        slug = os.path.basename(f).replace('.md', '')
        with open(f, 'r', encoding='utf-8') as fp:
            text = fp.read()
        title = re.search(r'title:\s*"([^"]+)"', text)
        desc = re.search(r'description:\s*"([^"]+)"', text)
        img = re.search(r'image:\s*"([^"]+)"', text)
        cat = re.search(r'category:\s*"([^"]+)"', text)
        posts.append({
            'slug': slug,
            'title': title.group(1) if title else slug,
            'description': desc.group(1) if desc else '',
            'image': img.group(1) if img else '/images/products/minimalist-spf50.jpg',
            'category': cat.group(1) if cat else 'general'
        })
    return posts

def generate_product_post(p):
    site_url = 'https://www.oraeskin.in'
    cat_tag = HASHTAG_SETS.get(p['category'], HASHTAG_SETS['general'])
    full_image_url = site_url + p['image']
    review_link = f"{site_url}/reviews/{p['id']}/"
    
    how = ('We compare specs, safety features and ratings so you don\'t have to'
           if p['category'] in ('hair-tools', 'tools') else 'We read the full ingredient list so you don\'t have to')
    caption = f"""{p['name']} by {p['brand']}: worth buying? 🤔

{p['verdict']}

{how} 🇮🇳
👉 Full review (link in bio): oraeskin.in/reviews/{p['id']}/

{cat_tag}
"""
    return {
        'id': p['id'],
        'type': 'product',
        'title': p['name'],
        'image_url': full_image_url,
        'caption': caption.strip(),
        'link': review_link
    }

def generate_blog_post(b):
    site_url = 'https://www.oraeskin.in'
    full_image_url = site_url + b['image']
    blog_link = f"{site_url}/blog/{b['slug']}/"
    
    caption = f"""📖 {b['title']}

{b['description']}

👉 Full guide (link in bio): oraeskin.in/blog/{b['slug']}/

{blog_hashtags(b['category'])}
"""
    return {
        'id': b['slug'],
        'type': 'blog',
        'title': b['title'],
        'image_url': full_image_url,
        'caption': caption.strip(),
        'link': blog_link
    }

# ==============================================================================
# BUFFER GRAPHQL API ENGINE
# ==============================================================================

def buffer_graphql_query(token, query, variables=None):
    clean_token = "".join(str(token).split()).strip("'\"") if token else ""
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f"Bearer {clean_token}",
        'User-Agent': 'OraeSkin-Publisher/1.0'
    }
    payload = {'query': query}
    if variables:
        payload['variables'] = variables
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request('https://api.buffer.com', data=data, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, context=SSL_CONTEXT) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        err_body = e.read().decode()
        print(f"❌ Buffer API Error ({e.code}): {err_body}")
        return None
    except Exception as e:
        print(f"❌ Buffer Request Error: {e}")
        return None

def get_buffer_channels(token):
    org_query = """
    query GetOrganizations {
      account {
        organizations {
          id
          name
        }
      }
    }
    """
    res = buffer_graphql_query(token, org_query)
    if not res or 'data' not in res or not res['data'].get('account'):
        print('❌ Could not retrieve Buffer account organizations. Please check your BUFFER_API_KEY.')
        return []
    
    orgs = res['data']['account'].get('organizations', [])
    all_channels = []
    for org in orgs:
        ch_query = """
        query GetChannels($orgId: OrganizationId!) {
          channels(input: { organizationId: $orgId }) {
            id
            name
            service
          }
        }
        """
        ch_res = buffer_graphql_query(token, ch_query, {'orgId': org['id']})
        if ch_res and 'data' in ch_res and ch_res['data'].get('channels'):
            for ch in ch_res['data']['channels']:
                ch['organizationId'] = org['id']
                all_channels.append(ch)
    return all_channels

def get_pinterest_boards(token, channel_id):
    q = """
    query GetBoards($id: ChannelId!) {
      channel(input: { id: $id }) {
        metadata {
          ... on PinterestMetadata {
            boards {
              serviceId
              name
            }
          }
        }
      }
    }
    """
    res = buffer_graphql_query(token, q, {'id': channel_id})
    if res and 'data' in res and res['data'].get('channel', {}).get('metadata', {}).get('boards'):
        return res['data']['channel']['metadata']['boards']
    return []

def post_to_buffer(token, channel, post_data, mode='addToQueue'):
    caption = post_data['caption']
    title = post_data['title']
    image_url = post_data['image_url']
    link = post_data.get('link', 'https://www.oraeskin.in')
    service = channel.get('service')

    post_input = {
        'channelId': channel['id'],
        'schedulingType': 'automatic',
        'mode': mode,
        'assets': [
            {
                'image': {
                    'url': image_url
                }
            }
        ]
    }
    
    if service == 'instagram':
        post_input['text'] = caption
        post_input['metadata'] = {
            'instagram': {
                'type': 'post',
                'shouldShareToFeed': True
            }
        }
    elif service == 'twitter':
        # 280-char limit for Twitter/X
        tweet_text = f"✨ {title}\n\nIngredient review & Amazon India guide: {link}\n\n#IndianSkincare #SkincareIndia"
        if len(tweet_text) > 275:
            tweet_text = tweet_text[:270] + "..."
        post_input['text'] = tweet_text
    elif service == 'facebook':
        # Buffer requires metadata.facebook.type. Facebook links are clickable,
        # so swap Instagram's "link in bio" line for the full URL.
        post_input['text'] = re.sub(r'👉 Full (review|guide) \(link in bio\): \S+', lambda m: f'👉 Full {m.group(1)}: {link}', caption)
        post_input['metadata'] = {'facebook': {'type': 'post'}}
    elif service == 'pinterest':
        boards = get_pinterest_boards(token, channel['id'])
        if not boards:
            print(f"⚠️ Skipping Pinterest ({channel['name']}): No boards created on Pinterest yet. Create a board on Pinterest to enable.")
            return None
        post_input['text'] = caption[:480]
        post_input['metadata'] = {
            'pinterest': {
                'boardServiceId': boards[0]['serviceId'],
                'title': title[:95],
                'url': link
            }
        }
    else:
        post_input['text'] = caption
        
    mutation = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post {
            id
            status
          }
        }
        ... on MutationError {
          message
        }
      }
    }
    """
    variables = {'input': post_input}
    return buffer_graphql_query(token, mutation, variables)

# ==============================================================================
# REELS: build a video with make_reel.py, upload it to Buffer, queue as a Reel
# ==============================================================================

REEL_SERVICES = ('instagram', 'facebook')

def reel_ready_products(products):
    # Reels need a local product photo and the review fields the slides use
    return [p for p in products if p['image'] and os.path.exists('public' + p['image'])]

def get_next_unposted_reel(products, history_data):
    pool = reel_ready_products(products)
    available = [p for p in pool if p['id'] not in history_data['published_reels']]
    if not available:
        print("🔄 Every product has had a Reel. Starting a new cycle...")
        history_data['published_reels'] = set()
        available = pool
    return random.choice(available)

def upload_to_buffer(token, path, organization_id):
    """Upload a local file to Buffer in one tus request; returns the asset id."""
    import base64
    clean_token = "".join(str(token).split()).strip("'\"")
    b64 = lambda v: base64.b64encode(v.encode()).decode()
    with open(path, 'rb') as f:
        data = f.read()
    req = urllib.request.Request('https://uploads.buffer.com/uploads', data=data, method='POST', headers={
        'Authorization': f'Bearer {clean_token}',
        'Tus-Resumable': '1.0.0',
        'Content-Type': 'application/offset+octet-stream',
        'Upload-Length': str(len(data)),
        'Upload-Metadata': f"filename {b64(os.path.basename(path))},organizationId {b64(organization_id)}",
        'User-Agent': 'OraeSkin-Publisher/1.0',
    })
    try:
        with urllib.request.urlopen(req, context=SSL_CONTEXT, timeout=180) as resp:
            asset = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        print(f"❌ Buffer upload error ({e.code}): {e.read().decode()[:500]}")
        return None
    if asset.get('status') != 'ready':
        print(f"⚠️ Uploaded asset status is '{asset.get('status')}', not ready yet.")
    return asset.get('id')

def post_reel_to_buffer(token, channel, post_data, asset_id, mode='addToQueue'):
    service = channel.get('service')
    text = post_data['caption']
    if service == 'instagram':
        metadata = {'instagram': {'type': 'reel', 'shouldShareToFeed': True}}
    else:
        text = re.sub(r'👉 Full (review|guide) \(link in bio\): \S+', lambda m: f'👉 Full {m.group(1)}: {post_data["link"]}', text)
        metadata = {'facebook': {'type': 'reel'}}
    mutation = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess { post { id status } }
        ... on MutationError { message }
      }
    }
    """
    return buffer_graphql_query(token, mutation, {'input': {
        'channelId': channel['id'], 'schedulingType': 'automatic', 'mode': mode, 'text': text,
        'assets': [{'video': {'id': asset_id, 'metadata': {'thumbnailOffset': 500}}}],
        'metadata': metadata,
    }})

# ==============================================================================
# CLI HANDLER
# ==============================================================================

if __name__ == '__main__':
    products = load_products()
    blogs = load_blog_posts()
    history_data = load_history()
    buffer_key = os.environ.get('BUFFER_API_KEY')

    if len(sys.argv) < 2 or sys.argv[1] == '--list':
        print(f"Available Products ({len(products)} total):")
        for idx, p in enumerate(products):
            status_tag = "✅ POSTED" if p['id'] in history_data['published_products'] else "⏳ UNPOSTED"
            print(f"{idx+1:2d}. [{status_tag}] {p['id']:30} | {p['brand']:15} | {p['badge']}")
        print('\nAvailable Commands:')
        print('  python3 scripts/instagram_publisher.py --history')
        print('  python3 scripts/instagram_publisher.py --buffer-random          # Posts next unposted product!')
        print('  python3 scripts/instagram_publisher.py --buffer-random-blog     # Posts next unposted blog!')
        print('  python3 scripts/instagram_publisher.py --buffer <product_id>')
        print('  python3 scripts/instagram_publisher.py --buffer-blog <blog_slug>')

    elif sys.argv[1] == '--history':
        pub_p = len(history_data['published_products'])
        pub_b = len(history_data['published_blogs'])
        print("=" * 60)
        print("📊 ORAESKIN SOCIAL MEDIA PUBLISHING TRACKER")
        print("=" * 60)
        print(f"🧴 Products Posted:     {pub_p} / {len(products)} ({len(products) - pub_p} remaining in cycle)")
        print(f"📚 Blog Guides Posted:  {pub_b} / {len(blogs)} ({len(blogs) - pub_b} remaining in cycle)")
        print(f"\nRecent Posts Log ({len(history_data['history'])} recorded):")
        for h in history_data['history'][-10:]:
            channels_str = ", ".join(h.get('channels', []))
            print(f"  • [{h.get('type','item').upper()}] {h.get('title','')} ({h.get('date','')[:10]}) → {channels_str}")
        print("=" * 60)

    elif sys.argv[1] == '--list-blogs':
        print(f"Available Blog Guides ({len(blogs)} total):")
        for idx, b in enumerate(sorted(blogs, key=lambda x: x['slug'])):
            status_tag = "✅ POSTED" if b['slug'] in history_data['published_blogs'] else "⏳ UNPOSTED"
            print(f"{idx+1:3d}. [{status_tag}] {b['slug']:55} | {b['title'][:40]}...")

    elif sys.argv[1] == '--buffer-channels':
        if not buffer_key:
            print('❌ Error: BUFFER_API_KEY environment variable is not set in .env')
            sys.exit(1)
        print('Fetching connected Buffer channels...')
        channels = get_buffer_channels(buffer_key)
        if not channels:
            print('No channels found or error querying API.')
        else:
            print(f"Connected Buffer Channels ({len(channels)}):")
            for ch in channels:
                print(f"  • ID: {ch['id']:35} | Service: {ch.get('service','unknown'):12} | Name: {ch.get('name','')}")

    elif sys.argv[1] in ['--buffer-reel', '--buffer-reel-random']:
        if not buffer_key:
            print('❌ Error: BUFFER_API_KEY environment variable is not set')
            sys.exit(1)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import tempfile
        import make_reel

        if sys.argv[1] == '--buffer-reel-random':
            p_match = get_next_unposted_reel(products, history_data)
        else:
            pid = sys.argv[2] if len(sys.argv) > 2 else ''
            p_match = next((p for p in products if p['id'] == pid), None)
            if not p_match:
                print(f"Product '{pid}' not found.")
                sys.exit(1)

        channels = [c for c in get_buffer_channels(buffer_key) if c.get('service') in REEL_SERVICES]
        if '--channel' in sys.argv:
            want = sys.argv[sys.argv.index('--channel') + 1].lower()
            channels = [c for c in channels if c.get('service') == want]
        if not channels:
            print('❌ No Instagram or Facebook channel found in Buffer.')
            sys.exit(1)

        post = generate_product_post(p_match)
        print(f"🎬 Building Reel for '{post['title']}'...")
        successful_channels = []
        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, f"{p_match['id']}-reel.mp4")
            make_reel.build(p_match['id'], video)
            assets = {}
            for ch in channels:
                org = ch['organizationId']
                if org not in assets:
                    print('  ⬆️ Uploading video to Buffer...')
                    assets[org] = upload_to_buffer(buffer_key, video, org)
                if not assets[org]:
                    continue
                print(f"  → Queuing Reel to {ch.get('service','').capitalize()} ({ch.get('name','')})...")
                res = post_reel_to_buffer(buffer_key, ch, post, assets[org])
                if res and 'data' in res and (res['data'].get('createPost') or {}).get('post'):
                    info = res['data']['createPost']['post']
                    print(f"    ✅ Success! (ID: {info['id']}, Status: {info['status']})")
                    successful_channels.append(ch.get('service'))
                else:
                    err = res and ((res.get('data') or {}).get('createPost') or {}).get('message') or (res or {}).get('errors')
                    print(f"    ⚠️ Notice: {err}")

        if successful_channels:
            history_data['published_reels'].add(p_match['id'])
            history_data['history'].append({
                'id': p_match['id'], 'type': 'reel', 'title': post['title'],
                'date': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'channels': successful_channels,
            })
            save_history(history_data)
            print(f"💾 Updated publishing history: Reel for '{p_match['id']}' recorded.")
        else:
            sys.exit(1)

    elif sys.argv[1] in ['--buffer', '--buffer-now', '--buffer-random', '--buffer-blog', '--buffer-random-blog']:
        if not buffer_key:
            print('❌ Error: BUFFER_API_KEY environment variable is not set in .env')
            sys.exit(1)

        channels = get_buffer_channels(buffer_key)
        if not channels:
            print('❌ Error: Could not connect to Buffer or no channels found. Please verify your BUFFER_API_KEY.')
            sys.exit(1)

        # Check if user specified a single channel flag: --channel <instagram|twitter|pinterest>
        target_channel_arg = None
        if '--channel' in sys.argv:
            idx = sys.argv.index('--channel')
            if len(sys.argv) > idx + 1:
                target_channel_arg = sys.argv[idx + 1].lower()

        if target_channel_arg:
            target_channels = [c for c in channels if c.get('service') == target_channel_arg]
            if not target_channels:
                print(f"❌ Channel '{target_channel_arg}' not found among connected channels.")
                sys.exit(1)
        else:
            target_channels = channels

        mode = 'shareNow' if sys.argv[1] == '--buffer-now' else 'addToQueue'

        # Pick item with deduplication
        if sys.argv[1] == '--buffer-random-blog':
            b_match = get_next_unposted_blog(blogs, history_data)
            post = generate_blog_post(b_match)
        elif sys.argv[1] == '--buffer-blog':
            slug = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith('--') else blogs[0]['slug']
            b_match = next((b for b in blogs if b['slug'] == slug), None)
            if not b_match:
                print(f"Blog '{slug}' not found.")
                sys.exit(1)
            if slug in history_data['published_blogs']:
                print(f"⚠️ Notice: Guide '{slug}' was previously published. Re-queueing as requested.")
            post = generate_blog_post(b_match)
        elif sys.argv[1] == '--buffer-random':
            p_match = get_next_unposted_product(products, history_data)
            post = generate_product_post(p_match)
        else:
            pid = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith('--') else products[0]['id']
            p_match = next((p for p in products if p['id'] == pid), None)
            if not p_match:
                print(f"Product '{pid}' not found.")
                sys.exit(1)
            if pid in history_data['published_products']:
                print(f"⚠️ Notice: Product '{pid}' was previously published. Re-queueing as requested.")
            post = generate_product_post(p_match)

        print(f"📢 Publishing '{post['title']}' across {len(target_channels)} channel(s)...")
        successful_channels = []
        for ch in target_channels:
            srv = ch.get('service', 'unknown').capitalize()
            ch_name = ch.get('name', '')
            print(f"  → Queuing to {srv} ({ch_name})...")
            res = post_to_buffer(buffer_key, ch, post, mode=mode)
            if res and 'data' in res and res['data'].get('createPost', {}).get('post'):
                p_info = res['data']['createPost']['post']
                print(f"    ✅ Success! (ID: {p_info['id']}, Status: {p_info['status']})")
                successful_channels.append(ch.get('service'))
            elif res:
                err_msg = res.get('data', {}).get('createPost', {}).get('message') or res.get('errors')
                print(f"    ⚠️ Notice: {err_msg}")

        # Record in history if at least one channel succeeded
        if successful_channels:
            if post.get('type') == 'product':
                history_data['published_products'].add(post['id'])
            elif post.get('type') == 'blog':
                history_data['published_blogs'].add(post['id'])

            history_data['history'].append({
                'id': post['id'],
                'type': post.get('type', 'product'),
                'title': post['title'],
                'date': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'channels': successful_channels
            })
            save_history(history_data)
            print(f"💾 Updated publishing history: '{post['id']}' marked as published.")
