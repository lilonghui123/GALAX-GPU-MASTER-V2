"""应用分类：按可执行文件规则自动归类，并支持用户覆盖与自定义分类"""
import os

CATEGORIES = ["游戏", "浏览器", "办公软件", "视频软件", "音乐软件", "下载工具", "系统程序", "其他应用"]

_RULES = {
    "浏览器": [
        "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "vivaldi.exe",
        "iexplore.exe", "360se.exe", "360chrome.exe", "qqbrowser.exe", "sogouexplorer.exe",
        "maxthon.exe", "theworld.exe", "arc.exe", "zen.exe", "chromium.exe", "librewolf.exe",
    ],
    "办公软件": [
        "winword.exe", "excel.exe", "powerpnt.exe", "outlook.exe", "onenote.exe", "msaccess.exe",
        "publisher.exe", "visio.exe", "wps.exe", "et.exe", "wpp.exe", "wpspdf.exe",
        "acrobat.exe", "acrord32.exe", "acrobatreader.exe", "foxitreader.exe", "foxitpdfreader.exe",
        "notepad.exe", "notepad++.exe", "sublime_text.exe", "code.exe", "code - insiders.exe",
        "idea64.exe", "pycharm64.exe", "webstorm64.exe", "clion64.exe", "goland64.exe",
        "devenv.exe", "rider64.exe", "studio64.exe", "eclipse.exe", "typora.exe", "obsidian.exe",
        "onenote.exe", "winword.exe", "wmplayer.exe", "wpscloudsvr.exe", "dingtalk.exe",
        "wxwork.exe", "feishu.exe", "lark.exe", "teams.exe", "zoom.exe", "slack.exe",
    ],
    "视频软件": [
        "potplayermini64.exe", "potplayermini.exe", "vlc.exe", "mpc-hc64.exe", "mpc-be64.exe",
        "mpc-be.exe", "mplayer.exe", "kmplayer.exe", "qqplayer.exe", "qqlive.exe",
        "iqiyi.exe", "qyclient.exe", "youku.exe", "bilibili.exe", "com.bilibili...exe",
        "tvnplayer.exe", "elmedia.exe", "mpv.exe", "mpvnet.exe", "moviestudio.exe",
    ],
    "音乐软件": [
        "qqmusic.exe", "cloudmusic.exe", "kugou.exe", "kuwo.exe", "spotify.exe",
        "foobar2000.exe", "aimp.exe", "musicbee.exe", "netease cloud music.exe",
        "applemusic.exe", "itunes.exe", "groove.exe", "mediamonkey.exe",
    ],
    "下载工具": [
        "thunder.exe", "thunderplatform.exe", "xldl.exe", "qbittorrent.exe", "utorrent.exe",
        "bittorrent.exe", "bitcomet.exe", "idman.exe", "idm.exe", "aria2c.exe", "motrix.exe",
        "freedownloadmanager.exe", "fdm.exe", "eagleget.exe", "jdownloader.exe", "mediaget.exe",
        "weiyun.exe", "baiduyunguanjia.exe", "mega.exe", "transmission.exe", "deluge.exe",
    ],
    "游戏": [
        "steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe", "wegame.exe",
        "battle.net.exe", "galaxyclient.exe", "uplay.exe", "upc.exe", "origin.exe",
        "eadesktop.exe", "riotclientservices.exe", "leagueclient.exe", "leagueclientux.exe",
        "valorant.exe", "gta5.exe", "cs2.exe", "csgo.exe", "dota2.exe", "genshinimpact.exe",
        "yuanshen.exe", "starrail.exe", "zenlesszonezero.exe", "minecraft.exe",
        "javaw.exe", "robloxplayerbeta.exe", "pubg.exe", "tslgame.exe", "apex_legends.exe",
    ],
}

_GAME_PATH_HINTS = (
    "\\steamapps\\common\\", "\\epic games\\", "\\wegameapps\\", "\\xboxgames\\",
    "\\games\\", "\\game\\", "\\蒸汽平台\\", "\\游戏\\",
)

_SYSTEM_EXES = {
    "system", "system idle process", "registry", "memory compression", "smss.exe",
    "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe", "lsass.exe", "svchost.exe",
    "fontdrvhost.exe", "dwm.exe", "explorer.exe", "sihost.exe", "taskhostw.exe",
    "ctfmon.exe", "conhost.exe", "runtimebroker.exe", "searchhost.exe",
    "startmenuexperiencehost.exe", "textinputhost.exe", "shellexperiencehost.exe",
    "applicationframehost.exe", "backgroundtaskhost.exe", "lockapp.exe", "userinit.exe",
    "spoolsv.exe", "audiodg.exe", "securityhealthservice.exe", "msmpeng.exe", "nissrv.exe",
    "securityhealthsystray.exe", "wmiprvse.exe", "dllhost.exe", "searchindexer.exe",
    "searchprotocolhost.exe", "searchfilterhost.exe", "wuauserv.exe", "trustedinstaller.exe",
    "tiworker.exe", "msiexec.exe", "taskmgr.exe", "mmc.exe", "regedit.exe", "cmd.exe",
    "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wsl.exe", "vmmem", "vmmemwsl",
    "nvcontainer.exe", "nvdisplay.container.exe", "nvidia web helper.exe",
    "nvidia share.exe", "nvsphelper64.exe", "nvtelemetrycontainer.exe",
    "amdow.exe", "amdrsserv.exe", "radeonsoftware.exe", "igfxem.exe", "igfxtray.exe",
    "rtkauduservice64.exe", "wavesysservice.exe", "audiosrv.exe",
}

_INDEX = {}
for _cat, _names in _RULES.items():
    for _n in _names:
        _INDEX[_n.lower()] = _cat


def base_name(exe):
    return os.path.basename(exe or "").strip().lower()


def category_for(exe, name="", cfg=None):
    """优先用户覆盖，其次自动规则；返回 (分类, 是否用户指定)"""
    base = base_name(exe) or base_name(name)
    if cfg is not None:
        overrides = cfg.get("overrides", {}) or {}
        for key in (base, (exe or "").lower()):
            if key and key in overrides:
                return overrides[key], True
        if not cfg.get("auto_category", True):
            return "其他应用", False

    if base in _SYSTEM_EXES:
        return "系统程序", False
    low_path = (exe or "").lower()
    if low_path.startswith("c:\\windows\\"):
        if "\\systemapps\\" in low_path or "\\system32\\" in low_path or "\\syswow64\\" in low_path:
            return "系统程序", False

    cat = _INDEX.get(base)
    if cat:
        return cat, False
    for hint in _GAME_PATH_HINTS:
        if hint in low_path:
            return "游戏", False
    if not low_path or low_path == base:
        return "其他应用", False
    return "其他应用", False


def all_categories(cfg=None):
    cats = list(CATEGORIES)
    if cfg is not None:
        for c in cfg.get("custom_categories", []) or []:
            if c and c not in cats:
                cats.append(c)
    return cats
