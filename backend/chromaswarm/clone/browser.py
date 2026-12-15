"""Anonymous Clone browsers use regular Chromium, including its modern headless GPU/media path.

The legacy headless shell can select a CPU renderer even on a machine with a working GPU. Do not
force SwiftShader or silently fall back: a different renderer/codec can change the site experience.
The browser owns only the contexts created by the caller, never a user's signed-in profile.
"""
from __future__ import annotations

import os


async def launch_chromium(playwright, **options):
    channel=os.environ.get('CHROMASWARM_CLONE_BROWSER_CHANNEL','chromium') or 'chromium'
    if channel not in ('chromium','chrome','msedge','shell'):
        raise ValueError('Clone browser channel must be chromium, chrome, msedge or shell')
    if channel!='shell':options['channel']=channel
    browser=await playwright.chromium.launch(**options)
    browser._cs_launch={'channel':channel,'headless':options.get('headless',True),
                        'version':browser.version}
    return browser
