"""Render shared templates and approved content into a static multipage site. No third-party dependencies."""
import json
import re
import shutil
import subprocess
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = 'https://dontasktalia.com'
INDEXNOW_KEY = '26f1b8c3c7dc4bc6b4676b8362008bba'
OG_IMAGE = f'{SITE}/assets/og.jpg'

AUTHOR = {
    '@type': 'Person',
    '@id': 'https://ciandidymos.com/#person',
    'name': 'Cian Didymos',
    'url': 'https://ciandidymos.com/',
    'jobTitle': 'Author',
}
TALIA = {
    '@type': 'Person',
    '@id': f'{SITE}/#talia',
    'name': 'Talia',
    'description': 'A fictional, synthetic character.',
    'url': f'{SITE}/about/',
}
WEBSITE = {
    '@type': 'WebSite',
    '@id': f'{SITE}/#website',
    'name': "Don't Ask Talia",
    'url': f'{SITE}/',
    'inLanguage': 'en',
    'publisher': {'@id': AUTHOR['@id']},
    'about': {'@id': TALIA['@id']},
}
BOOK = {
    '@type': 'Book',
    '@id': 'https://beliefandlove.com/#book',
    'name': 'Belief and Love',
    'url': 'https://beliefandlove.com/',
    'author': {'@id': AUTHOR['@id']},
}


def render_advice(items):
    topics = []
    lines = []
    for item in items:
        topic, text = item['topic'].strip(), item['text'].strip()
        if not topic or not text:
            raise ValueError('Advice requires a topic and text.')
        if topic not in topics:
            topics.append(topic)
        lines.append(f'<li data-topic="{escape(topic, quote=True)}">{escape(text)}</li>')
    options = ''.join(f'<option value="{escape(t, quote=True)}">{escape(t)}</option>' for t in topics)
    return options, '\n'.join(lines)


def render_ask_form(advice_options, site_key):
    if not site_key:
        return '<p>The mailbox is closed for now.</p>'
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', site_key):
        raise ValueError('Ask Talia needs a valid Turnstile site key.')
    return f'''<form class="ask-form" action="/api/ask" method="post" aria-describedby="ask-privacy">
  <label for="ask-question">Question (up to 500 characters)</label>
  <textarea id="ask-question" name="question" required maxlength="500" rows="5"></textarea>
  <label for="ask-topic">Topic</label>
  <select id="ask-topic" name="topic" required>
    <option value="">Choose a topic</option>{advice_options}<option>Something else</option>
  </select>
  <label for="ask-name">Name or handle (optional)</label>
  <input id="ask-name" name="name" maxlength="60" autocomplete="nickname">
  <div hidden><label for="ask-website">Leave this blank</label><input id="ask-website" name="website" tabindex="-1" autocomplete="off"></div>
  <p id="ask-privacy">By sending this, you agree that an approved answer may appear here with your question and any name you provide. Leave the name blank to stay anonymous. We use Cloudflare Turnstile and a daily IP-derived identifier to limit spam.</p>
  <div class="cf-turnstile" data-sitekey="{site_key}" data-action="ask_talia" data-size="compact"></div>
  <noscript><p>Enable JavaScript to complete the spam check and send a question.</p></noscript>
  <button type="submit" class="btn">Send question</button>
</form>
<script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>'''


def render_ask_pairs(pairs):
    if not pairs:
        return '<p>No answered questions have been published yet.</p>'
    articles = []
    for pair in pairs:
        approved_date = date.fromisoformat(pair['date'])
        byline = f' · {escape(pair["name"])}' if pair['name'] else ''
        articles.append(f'''<article class="ask-pair">
  <h3>{escape(pair['question'])}</h3>
  <p class="caption"><time datetime="{approved_date.isoformat()}">{approved_date:%B %d, %Y}</time>{byline}</p>
  <p>{escape(pair['answer'])}</p>
</article>''')
    return '\n'.join(articles)


def render_journal(entries):
    published = []
    slugs = set()
    for entry in entries:
        # Drafts never become part of the public HTML.
        if entry.get('published') is not True:
            continue
        slug = entry['slug']
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug) or slug in slugs:
            raise ValueError('Published journal entries need unique lowercase hyphenated slugs.')
        slugs.add(slug)
        published_date = date.fromisoformat(entry['date'])
        if not entry['title'].strip() or not isinstance(entry['paragraphs'], list) or not entry['paragraphs'] or any(
            not isinstance(p, str) or not p.strip() for p in entry['paragraphs']
        ):
            raise ValueError('Published journal entries need a title and nonempty paragraphs.')
        paragraphs = ''.join(f'<p>{escape(p)}</p>' for p in entry['paragraphs'])
        readable_date = f'{published_date:%B} {published_date.day}, {published_date.year}'
        published.append((published_date, slug, entry['title'], f'''<article class="journal-entry" id="journal-{slug}" aria-labelledby="title-{slug}">
<time datetime="{published_date.isoformat()}">{readable_date}</time>
<h3 id="title-{slug}"><a href="#journal-{slug}">{escape(entry['title'])}</a></h3>
{paragraphs}<span class="hand" aria-label="Signed Talia">— T.</span></article>'''))
    if not published:
        return '''<div class="journal-empty"><span class="chip">A FRESH PAGE</span><h3>The notebook is open.</h3><p>No public entries yet. When the first one is ready, you'll find it here.</p><span class="hand">Leaving a little room for tomorrow.</span></div>'''
    return '\n'.join(html for _, _, _, html in sorted(published, key=lambda item: item[0], reverse=True))


def published_journal_entries(entries):
    published = []
    for entry in entries:
        if entry.get('published') is not True:
            continue
        published.append({
            'slug': entry['slug'],
            'date': entry['date'],
            'title': entry['title'],
        })
    published.sort(key=lambda item: item['date'], reverse=True)
    return published


def replace_block(html, name, content):
    pattern = rf'(<!-- {name}_START -->).*?(<!-- {name}_END -->)'
    result, count = re.subn(pattern, lambda match: match[1] + '\n' + content + '\n' + match[2], html, flags=re.S)
    if count != 1:
        raise ValueError(f'Expected one {name} content block, found {count}.')
    return result


def git_lastmod(*paths):
    """Latest commit date for these paths, or today if the working tree has uncommitted changes."""
    today = date.today().isoformat()
    dates = []
    for path in paths:
        rel = str(path)
        dirty = subprocess.run(
            ['git', 'status', '--porcelain', '--', rel], cwd=ROOT, capture_output=True, text=True
        )
        if dirty.returncode == 0 and dirty.stdout.strip():
            dates.append(today)
        log = subprocess.run(
            ['git', 'log', '-1', '--format=%cs', '--', rel], cwd=ROOT, capture_output=True, text=True
        )
        if log.returncode == 0 and log.stdout.strip():
            dates.append(log.stdout.strip())
    return max(dates) if dates else today


def json_ld_script(graph):
    payload = {'@context': 'https://schema.org', '@graph': graph}
    # Keep JSON-LD from breaking out of the script tag if a value ever contains "<".
    return json.dumps(payload, ensure_ascii=False, indent=2).replace('<', r'\u003c')


def page_json_ld(page, journal_posts):
    url = f'{SITE}{page["path"]}'
    webpage = {
        '@type': 'WebPage',
        '@id': f'{url}#webpage',
        'url': url,
        'name': page['title'],
        'description': page['description'],
        'isPartOf': {'@id': WEBSITE['@id']},
        'inLanguage': 'en',
    }
    if page['key'] == 'home':
        site = dict(WEBSITE)
        site['description'] = page['description']
        return [site, TALIA, AUTHOR]
    if page['key'] == 'about':
        person = dict(TALIA)
        person['description'] = 'A fictional, synthetic character with a hoodie and a film camera.'
        person['author'] = {'@id': AUTHOR['@id']}
        person['subjectOf'] = {'@id': BOOK['@id']}
        webpage['mainEntity'] = {'@id': TALIA['@id']}
        return [webpage, person, AUTHOR, BOOK]
    if page['key'] == 'journal':
        blog = {
            '@type': 'Blog',
            '@id': f'{url}#blog',
            'name': page['title'],
            'url': url,
            'description': page['description'],
            'inLanguage': 'en',
            'author': {'@id': TALIA['@id']},
            'publisher': {'@id': AUTHOR['@id']},
        }
        if journal_posts:
            blog['blogPost'] = [
                {
                    '@type': 'BlogPosting',
                    'headline': post['title'],
                    'datePublished': post['date'],
                    'url': f'{url}#journal-{post["slug"]}',
                    'author': {'@id': TALIA['@id']},
                    'isPartOf': {'@id': blog['@id']},
                }
                for post in journal_posts
            ]
        webpage['mainEntity'] = {'@id': blog['@id']}
        return [webpage, blog, TALIA, AUTHOR]
    if page['key'] == 'book':
        book = dict(BOOK)
        book['description'] = 'A dark novel by Cian Didymos. For readers 18+.'
        prequel = {
            '@type': 'Book',
            'name': "A Remnant's Tale",
            'description': 'The free prequel to Belief and Love.',
            'author': {'@id': AUTHOR['@id']},
        }
        webpage['about'] = {'@id': BOOK['@id']}
        webpage['mentions'] = [prequel, TALIA]
        return [webpage, book, AUTHOR, TALIA]
    if page['key'] == 'bad-advice':
        work = {
            '@type': 'CreativeWork',
            '@id': f'{url}#work',
            'name': page['title'],
            'url': url,
            'description': page['description'],
            'inLanguage': 'en',
            'author': {'@id': TALIA['@id']},
            'publisher': {'@id': AUTHOR['@id']},
        }
        webpage['mainEntity'] = {'@id': work['@id']}
        return [webpage, work, TALIA, AUTHOR]
    return [webpage, TALIA, AUTHOR]


PAGES = [
    {
        'key': 'home',
        'label': 'Home',
        'path': '/',
        'title': 'Talia — Comedy, Cameras, and Bad Advice',
        'description': 'Talia is a fictional, synthetic comedian with a film camera and a porch light on. Come in for bad advice, a public journal, and the world she came from.',
        'changefreq': 'weekly',
        'priority': '1.0',
        'sources': ['templates/home.html', 'templates/layout.html', 'build.py'],
    },
    {
        'key': 'bad-advice',
        'label': 'Bad Advice',
        'path': '/bad-advice/',
        'title': 'Bad Advice with Talia',
        'description': 'Prewritten comedy from Talia, a fictional synthetic character. Pick a subject and get terrible advice, plus skit videos from the comedy notebook.',
        'changefreq': 'weekly',
        'priority': '0.9',
        'sources': ['templates/bad-advice.html', 'templates/layout.html', 'content/advice.json', 'build.py'],
    },
    {
        'key': 'ask',
        'label': 'Ask Talia',
        'path': '/ask/',
        'title': 'Ask Talia — Questions and Answers',
        'description': 'Send a question to Talia, a fictional, synthetic character, and read selected questions and answers from her notebook after human review.',
        'changefreq': 'weekly',
        'priority': '0.8',
        'sources': ['templates/ask.html', 'templates/layout.html', 'content/ask-pairs.json',
                    'content/ask-settings.json', 'build.py'],
    },
    {
        'key': 'journal',
        'label': 'Journal',
        'path': '/journal/',
        'title': 'Talia’s Public Journal',
        'description': 'Talia’s public journal: little observations and entries she wants to keep, including First Light and Kept. A human author reviews each one first.',
        'changefreq': 'weekly',
        'priority': '0.9',
        'sources': ['templates/journal.html', 'templates/layout.html', 'content/journal.json', 'build.py'],
    },
    {
        'key': 'about',
        'label': 'About',
        'path': '/about/',
        'title': 'About Talia — Don’t Ask Talia',
        'description': 'Meet Talia, a fictional, synthetic character with a hoodie and a film camera. She came from Belief and Love by Cian Didymos and keeps her own choices.',
        'changefreq': 'monthly',
        'priority': '0.8',
        'sources': ['templates/about.html', 'templates/layout.html', 'build.py'],
    },
    {
        'key': 'contact-sheet',
        'label': 'Contact Sheet',
        'path': '/contact-sheet/',
        'title': 'Contact Sheet — Talia',
        'description': 'Talia’s film-camera contact sheet: illustrations of her in the first frames, and unexposed slots waiting for photos and videos she hasn’t taken yet.',
        'changefreq': 'monthly',
        'priority': '0.7',
        'sources': ['templates/contact-sheet.html', 'templates/layout.html', 'build.py'],
    },
    {
        'key': 'taste',
        'label': 'Taste',
        'path': '/taste/',
        'title': 'Music & Movie Night — Talia',
        'description': 'Talia’s own music and movie picks, from Diablo Swing Orchestra, Skeletoon, and ’Til Tuesday to The Fellowship of the Ring and Nosferatu.',
        'changefreq': 'monthly',
        'priority': '0.7',
        'sources': ['templates/taste.html', 'templates/layout.html', 'build.py'],
    },
    {
        'key': 'letters',
        'label': 'Letters',
        'path': '/letters/',
        'title': 'Letters — Talia',
        'description': 'A short public note from Talia for whoever finds the porch light on. Her letters to her sister stay private; this one is left out on the page.',
        'changefreq': 'monthly',
        'priority': '0.7',
        'sources': ['templates/letters.html', 'templates/layout.html', 'build.py'],
    },
    {
        'key': 'book',
        'label': 'The Book',
        'path': '/book/',
        'title': 'The Book — Talia',
        'description': 'Talia came from Belief and Love, a dark novel by Cian Didymos. That story is finished; she has her own tastes now. The free prequel is A Remnant’s Tale.',
        'changefreq': 'monthly',
        'priority': '0.8',
        'sources': ['templates/book.html', 'templates/layout.html', 'build.py'],
    },
]


def write_sitemap(output):
    urls = []
    for page in PAGES:
        lastmod = git_lastmod(*page['sources'])
        urls.append(
            '  <url>\n'
            f'    <loc>{SITE}{page["path"]}</loc>\n'
            f'    <lastmod>{lastmod}</lastmod>\n'
            f'    <changefreq>{page["changefreq"]}</changefreq>\n'
            f'    <priority>{page["priority"]}</priority>\n'
            '  </url>'
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + '\n'.join(urls)
        + '\n</urlset>\n'
    )
    (output / 'sitemap.xml').write_text(xml)


def build_site(output):
    options, advice = render_advice(json.loads((ROOT / 'content/advice.json').read_text()))
    journal_data = json.loads((ROOT / 'content/journal.json').read_text())
    journal = render_journal(journal_data)
    journal_posts = published_journal_entries(journal_data)
    layout = (ROOT / 'templates/layout.html').read_text()
    output.mkdir(parents=True, exist_ok=True)
    for page in PAGES:
        content = (ROOT / f'templates/{page["key"]}.html').read_text()
        if page['key'] == 'bad-advice':
            content = replace_block(content, 'ADVICE_TOPICS', options)
            content = replace_block(content, 'ADVICE', advice)
        elif page['key'] == 'ask':
            settings = json.loads((ROOT / 'content/ask-settings.json').read_text())
            pairs = json.loads((ROOT / 'content/ask-pairs.json').read_text())
            content = replace_block(content, 'ASK_FORM', render_ask_form(options, settings['turnstile_site_key']))
            content = replace_block(content, 'ASK_PAIRS', render_ask_pairs(pairs))
        elif page['key'] == 'journal':
            content = replace_block(content, 'JOURNAL', journal)
        if page['key'] != 'home':
            content = f'<div class="film page-content">{content}</div>'
        nav = ''.join(
            f'<a href="{item["path"]}"'
            + (' aria-current="page"' if item['key'] == page['key'] else '')
            + f'>{escape(item["label"])}</a>' for item in PAGES
        )
        values = {
            'TITLE': escape(page['title'], quote=True),
            'DESCRIPTION': escape(page['description'], quote=True),
            'URL': escape(f'{SITE}{page["path"]}', quote=True),
            'JSONLD': json_ld_script(page_json_ld(page, journal_posts)),
            'PAGE': page['key'],
            'NAV': nav,
            'CONTENT': content,
        }
        html = re.sub(r'{{([A-Z]+)}}', lambda match: values[match[1]], layout)
        destination = output if page['key'] == 'home' else output / page['key']
        destination.mkdir(exist_ok=True)
        (destination / 'index.html').write_text(html)
    for name in ['404.html', 'style.css', 'script.js', 'favicon.svg', '_headers', '_routes.json', 'robots.txt', 'humans.txt',
                 f'{INDEXNOW_KEY}.txt']:
        shutil.copy2(ROOT / name, output / name)
    shutil.copytree(ROOT / 'assets', output / 'assets', dirs_exist_ok=True)
    write_sitemap(output)


def main():
    build_site(ROOT / 'public')
    print(f'Prepared {len(PAGES)} pages in public/ for static hosting.')


if __name__ == '__main__':
    main()
