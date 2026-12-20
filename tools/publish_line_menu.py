"""Validate the LINE menu; --apply publishes it without sending any chat messages."""
import argparse
import ast
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
API = 'https://api.line.me/v2/bot'
DATA_API = 'https://api-data.line.me/v2/bot'


def load_token():
    token = os.environ.get('LINE_CHANNEL_ACCESS_TOKEN')
    if token:
        return token
    # Read the existing configuration without importing bot.py or its startup I/O.
    for node in ast.parse((ROOT / 'bot.py').read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == 'LINE_CHANNEL_ACCESS_TOKEN' for t in node.targets):
                return ast.literal_eval(node.value)
    raise RuntimeError('LINE_CHANNEL_ACCESS_TOKEN is not configured')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Create and set the default rich menu')
    args = parser.parse_args()
    menu = json.loads((ROOT / 'assets/line-rich-menu.json').read_text(encoding='utf-8'))
    image = (ROOT / 'assets/line-rich-menu.png').read_bytes()
    assert len(image) < 1_000_000, 'LINE rich menu image must be under 1 MB'
    session = requests.Session()
    session.headers['Authorization'] = 'Bearer ' + load_token()
    response = session.post(API + '/richmenu/validate', json=menu, timeout=30)
    response.raise_for_status()
    quick_reply = {'type': 'text', 'text': menu['chatBarText'], 'quickReply': {'items': [
        {'type': 'action', 'action': area['action']} for area in menu['areas']
    ]}}
    response = session.post(API + '/message/validate/reply', json={'messages': [quick_reply]}, timeout=30)
    response.raise_for_status()
    if not args.apply:
        print(json.dumps({'rich_menu_valid': True, 'quick_reply_valid': True, 'image_bytes': len(image)}))
        return

    response = session.get(API + '/user/all/richmenu', timeout=30)
    if response.status_code != 404:
        response.raise_for_status()
    previous_default = response.json() if response.status_code == 200 else None
    response = session.get(API + '/richmenu/list', timeout=30)
    response.raise_for_status()
    previous_menus = response.json()
    backup = Path.home() / '.codex/backups' / ('line-menu-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f') + '.json')
    backup.parent.mkdir(parents=True, exist_ok=True)
    state = {'previous_default': previous_default, 'previous_menus': previous_menus}
    backup.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    response = session.post(API + '/richmenu', json=menu, timeout=30)
    response.raise_for_status()
    new_id = response.json()['richMenuId']
    state['new_rich_menu_id'] = new_id
    backup.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    response = session.post(DATA_API + f'/richmenu/{new_id}/content',
                            headers={'Content-Type': 'image/png'}, data=image, timeout=30)
    response.raise_for_status()
    response = session.post(API + f'/user/all/richmenu/{new_id}', timeout=30)
    response.raise_for_status()
    response = session.get(API + '/user/all/richmenu', timeout=30)
    response.raise_for_status()
    assert response.json()['richMenuId'] == new_id
    response = session.get(API + f'/richmenu/{new_id}', timeout=30)
    response.raise_for_status()
    assert response.json()['areas'] == menu['areas']
    print(json.dumps({'published': True, 'rich_menu_id': new_id, 'backup': str(backup)}))


if __name__ == '__main__':
    main()
