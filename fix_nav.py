import os
import re

templates_dir = r"d:\Traffic_flow\templates"

route_map = {
    "index.html": "{{ url_for('home') }}",
    "home.html": "{{ url_for('home') }}",
    "predict.html": "{{ url_for('prediction') }}",
    "predication.html": "{{ url_for('prediction') }}",
    "live-data.html": "{{ url_for('live_data') }}",
    "about.html": "{{ url_for('about') }}",
    "sign_in.html": "{{ url_for('sign_in') }}",
    "login.html": "{{ url_for('sign_in') }}",
    "sign_up.html": "{{ url_for('sign_up') }}",
    "signup.html": "{{ url_for('sign_up') }}",
    "history.html": "{{ url_for('history') }}",
    "index.html#insights": "{{ url_for('home') }}#insights"
}

for filename in os.listdir(templates_dir):
    if filename.endswith(".html"):
        filepath = os.path.join(templates_dir, filename)
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
            
        for old, new in route_map.items():
            content = content.replace(f'href="{old}"', f'href="{new}"')
            
        # replace the nav-actions div to include the auth check
        nav_actions_regex = re.compile(r'<div class="nav-actions">\s*<a class="btn btn-ghost".*?</a>\s*<a class="btn btn-dark".*?</a>\s*</div>', re.DOTALL)
        
        replacement = """<div class="nav-actions">
      {% if session.get('user_id') %}
      <a class="btn btn-ghost" href="{{ url_for('history') }}">
        <svg viewBox="0 0 24 24" fill="none" stroke-width="1.7" width="15" height="15"><path d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
        History
      </a>
      <a class="btn btn-dark" href="{{ url_for('sign_out') }}">
        Sign out
      </a>
      {% else %}
      <a class="btn btn-ghost" href="{{ url_for('sign_in') }}">
        <svg viewBox="0 0 24 24" fill="none" stroke-width="1.7" width="15" height="15"><path d="M15 3h4v18h-4"/><path d="M10 17l5-5-5-5"/><path d="M15 12H3"/></svg>
        Sign in
      </a>
      <a class="btn btn-dark" href="{{ url_for('sign_up') }}">
        <span class="dot" aria-hidden="true"></span>
        Sign up
      </a>
      {% endif %}
    </div>"""

        content = nav_actions_regex.sub(replacement, content)
            
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)

print("Navbar links fixed.")
