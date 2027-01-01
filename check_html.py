"""Fail if index.html is missing required structure or controls."""
from html.parser import HTMLParser
from pathlib import Path

REQUIRED_IDS = {
    'calendar', 'today', 'sample', 'back', 'forward',
    'view', 'msg', 'engine', 'pick', 'choices', 'save',
}
REQUIRED_TEXT = ('KapSync', 'Duty board', 'Roll call', 'Honours', 'Sample day')


class PageCheck(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for name, value in attrs:
            if name == 'id' and value:
                self.ids.add(value)


def main():
    html = Path(__file__).with_name('index.html').read_text()
    parser = PageCheck()
    parser.feed(html)
    parser.close()
    missing_ids = sorted(REQUIRED_IDS - parser.ids)
    missing_text = [item for item in REQUIRED_TEXT if item not in html]
    problems = []
    if '<html' not in html.lower() or 'lang="en"' not in html:
        problems.append('missing html lang=en')
    if 'title' not in parser.tags:
        problems.append('missing title')
    if missing_ids:
        problems.append('missing ids: ' + ', '.join(missing_ids))
    if missing_text:
        problems.append('missing text: ' + ', '.join(missing_text))
    if 'fetch(' not in html or '/api?date=' not in html:
        problems.append('planner does not call the local API')
    if problems:
        raise SystemExit('HTML check failed: ' + '; '.join(problems))
    print('HTML check passed')


if __name__ == '__main__':
    main()
