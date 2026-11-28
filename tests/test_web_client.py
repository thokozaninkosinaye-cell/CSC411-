"""Static checks on the web client, including the light/dark mode toggle."""
import os
import re
import shutil
import subprocess
import unittest

STATIC = os.path.join(os.path.dirname(__file__), "..", "gateway", "static")
ROOT = os.path.join(os.path.dirname(__file__), "..")


def read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as fh:
        return fh.read()


class ThemeToggle(unittest.TestCase):
    def test_page_has_toggle_button_and_loads_theme_script_in_head(self):
        html = read("index.html")
        self.assertIn('id="theme-toggle"', html)
        head = html.split("</head>")[0]
        self.assertIn('/static/theme.js', head)               # in <head>: theme applied before first paint

    def test_css_defines_both_themes_with_variables(self):
        css = read("style.css")
        self.assertIn(':root[data-theme="dark"]', css)
        self.assertIn("color-scheme:dark", css)
        light = re.search(r":root\{(.*?)\}", css, re.S).group(1)
        dark = re.search(r':root\[data-theme="dark"\]\{(.*?)\}', css, re.S).group(1)
        light_vars = set(re.findall(r"(--[a-z-]+):", light))
        dark_vars = set(re.findall(r"(--[a-z-]+):", dark))
        self.assertEqual(light_vars, dark_vars)                # no variable left without a dark value

    def test_no_hardcoded_page_colours_outside_the_variables(self):
        css = read("style.css")
        body_rules = css.split("\n", 6)[-1]                    # everything after the :root blocks
        for selector in ("body{", ".card{", "input,select,textarea{", "table{", "th,td{", "pre{"):
            rule = next(l for l in body_rules.splitlines() if l.startswith(selector) or selector in l)
            self.assertNotRegex(rule, r"background:#(?!ffffff)[0-9a-fA-F]{3,6}\b", rule)

    def test_no_inline_script_or_handlers(self):
        html = read("index.html")
        self.assertNotRegex(html, r"<script(?![^>]*\ssrc=)")
        self.assertNotIn("onclick=", html)

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_toggle_behaviour_in_simulated_browser(self):
        r = subprocess.run(["node", os.path.join("tests", "theme_behaviour.js")], cwd=ROOT,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("all behaviour checks passed", r.stdout)


class LoginPage(unittest.TestCase):
    def test_login_and_signup_forms_exist_and_app_is_hidden_until_signed_in(self):
        html = read("index.html")
        for needle in ('id="login-form"', 'id="signup-form"', 'autocomplete="current-password"',
                       'autocomplete="new-password"', 'id="auth-view"', 'id="app-view" hidden', 'data-action="logout"'):
            self.assertIn(needle, html)

    def test_client_calls_login_and_register_and_keeps_no_token_in_storage(self):
        js = read("app.js")
        self.assertIn("/api/v1/auth/login", js)
        self.assertIn("/api/v1/auth/register", js)
        self.assertNotIn("localStorage", js)
        self.assertNotIn("sessionStorage", js)


if __name__ == "__main__":
    unittest.main()
