"""Game-server message handlers for the offline Hardcore Mecha beta.

Each handler gets (player, request_dict) and returns a list of (msg_name, obj)
to send.  Messages without a handler fall back to an empty GCxxx reply.
Field names are the .proto snake_case names.
"""
import json, os, time

import gamedata
import modes
import rewards

HANDLERS = {}
STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'players')
os.makedirs(STATE_DIR, exist_ok=True)


def on(*names):
    def deco(fn):
        for n in names:
            HANDLERS['protos.' + n] = fn
        return fn
    return deco


class Player:
    """Persistent per-account state (players/<uid>.json)."""

    def __init__(self, uid):
        self.uid = uid
        self.path = os.path.join(STATE_DIR, '%d.json' % uid)
        if os.path.exists(self.path):
            self.d = json.load(open(self.path, encoding='utf-8'))
        else:
            self.d = self.new_state()
        self.migrate()
        self.save()

    def migrate(self):
        d = self.d
        d.setdefault('items', {})
        d.setdefault('buildings', {str(t): {'type': t, 'level': 1, 'unlock_state': 3,
                                            'levelup_progress': {'complete': True}, 'received_unlock_tip': True}
                                   for t in range(1, 12)})
        d.setdefault('stamina_ts', int(time.time()))
        d['wallet'].setdefault('stamina', 120)
        d.setdefault('story', {})
        d.setdefault('hard_story', {})
        if 'mechas' not in d:
            d['mechas'], d['pilots'], d['teams'] = starter_roster()
            d['combat_team'] = d['teams'][0]['name']

    def new_state(self):
        now = int(time.time())
        portrait = gamedata.default_portrait_id()
        return {
            'name': 'Pilot', 'corps_name': 'Offline', 'level': 1, 'experience': 0,
            'registered_time': now,
            'wallet': dict(CONFIG.get('starter_wallet', {'cash': 100000, 'free_diamond': 10000, 'stamina': 120})),
            'items': {gamedata._by_path[k]: v for k, v in CONFIG.get('starter_items', {}).items()},
            'portrait_id': portrait,
            'portraits': {portrait: 2},  # PortraitState: 0 NotHas, 1 Unselect, 2 Select
            'user_settings': {'init': False},
            'story': {}, 'hard_story': {},
        }

    def save(self):
        json.dump(self.d, open(self.path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


CONFIG = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json'), encoding='utf-8'))


def _new_mecha(guid, iid, level=1):
    ma = gamedata.mecha_attributes(level)
    return dict(ma, id=guid, instance_id=iid, level=level, rank=1, combat_num=gamedata.combat_num(ma),
                energy_system={'level': 1})


def _new_pilot(guid, iid, level=1):
    return dict(gamedata.pilot_attributes(level), id=guid, instance_id=iid, level=level, potential=1,
                yoke_level=1, stamina=100, favor_info={'favor_level': 1})


def starter_roster(level=1):
    """config.json starter_roster: 'story' (official story trio) or 'all' (every playable unit)."""
    if CONFIG.get('starter_roster') == 'all':
        pairs = list(zip([m['guid'] for m in gamedata.player_mechas()],
                         [x['guid'] for x in gamedata.player_pilots()] + [None] * 99))
    else:
        pairs = [(gamedata._by_path[e['mecha']], gamedata._by_path.get(e.get('pilot', ''), None))
                 for e in CONFIG['story_starter']]
    mechas, pilots = [], []
    for i, (mg, pg) in enumerate(pairs):
        m = _new_mecha(mg, 1000 + i, level)
        mechas.append(m)
        if pg:
            pl = _new_pilot(pg, 2000 + i, level)
            m['pilot_instance_id'], pl['mecha_sn'] = pl['instance_id'], m['instance_id']
            pilots.append(pl)
    if CONFIG.get('starter_roster') == 'all':      # leftover pilots without mecha
        have = {x['id'] for x in pilots}
        for x in gamedata.player_pilots():
            if x['guid'] not in have:
                pilots.append(_new_pilot(x['guid'], 2000 + len(pilots), level))
    teams = []
    for t in range(CONFIG.get('team_count', 8)):
        ids = [mechas[(t * 5 + k) % len(mechas)]['instance_id'] for k in range(min(5, len(mechas)))]
        teams.append({'name': str(t + 1),
                      'members': [{'mecha_instance_id': x} for x in ids[:3]],
                      'support_mechas': [{'mecha_instance_id': x} for x in ids[3:5]]})
    return mechas, pilots, teams


# ------------------------------------------------------------------ login / enter
@on('CGLogin')
def cg_login(p, req):
    return [('protos.GCLogin', {
        'error': 0, 'route': req.get('route', {}), 'login_key': 'offline',
        'guid': p.uid, 'name': p.d['name'], 'level': p.d['level'],
        'current_time': int(time.time() * 1000), 'game_server_id': 1})]


@on('CSPing')
def cs_ping(p, req):
    return [('protos.SCPong', {'code': req.get('code', 0)})]


@on('CGNovice')
def cg_novice(p, req):
    return [('protos.GCNovice', {'is_novice': False, 'skip_all': True})]


@on('CGEnterGame')
def cg_enter_game(p, req):
    now = int(time.time())
    d = p.d
    empty_world = {'error': 0, 'world': {}}
    pre = [
        story_world_msg(p, False),
        story_world_msg(p, True),
        ('protos.GCMaterialWorldInfo', modes.material_world(p)),
        ('protos.GCActivityWorldInfo', empty_world),
        ('protos.GCCharacterWorldInfo', empty_world),
        ('protos.GCMotherShipWorldInfo', empty_world),
        gaiden_world_msg(p),
        ('protos.GCTowerWorldInfo', modes.tower_world(p, 0)),
        ('protos.GCRequestScienceInfo', {'sciences': gamedata.all_sciences()}),
        ('protos.GCRequestDevelopInfo', {}),
        ('protos.GCRequestResourceBuildingInfo', {}),
        ('protos.GCSendUserSettings', {'user_settings': d['user_settings']}),
    ]
    rewards.regen_stamina(p)
    import quests as _q
    if not _q.state(p)['daily']['events'].get('LOGIN'):
        _q.bump(p, 'LOGIN')
    p.save()
    return pre + [('protos.GCEnterGame', {'error': 0, 'user_info': {
        'wallet': d['wallet'],
        'mechas': {m['instance_id']: m for m in d['mechas']},
        'pilots': {x['instance_id']: x for x in d['pilots']},
        'teams': d['teams'],
        'development_builds': {int(k): v for k, v in d['buildings'].items()},
        'base_info': rewards.base_info(p),
    }})]


# ------------------------------------------------------------------ profile
@on('CGShowPortraits')
def cg_show_portraits(p, req):
    return [('protos.GCShowPortraits', {'have_portraits': p.d['portraits']})]


@on('CGUserShowInfo')
def cg_user_show_info(p, req):
    return [('protos.GCUserShowInfo', {
        'player_guid': req.get('player_guid', p.uid),
        'show_info': {'portrait_id': p.d['portrait_id']},
        'max_mecha_count': 0, 'max_pilot_count': 0})]


@on('CGSaveUserSettings')
def cg_save_user_settings(p, req):
    """Settings screen -> keep them in the save (GCSendUserSettings sends them back at login)."""
    us = req.get('user_settings') or {}
    if us.get('init'):
        p.d['user_settings'] = us
        p.save()
    return [('protos.GCSaveUserSettings', {})]


@on('CGWalletInfo')
def cg_wallet_info(p, req):
    rewards.regen_stamina(p)
    p.save()
    return [('protos.GCWalletInfo', {'wallet': p.d['wallet']})]


@on('CGRequestBag')
def cg_request_bag(p, req):
    return [('protos.GCRequestBag', {'items': rewards.bag(p)})]


@on('CGRequestBaseInfo')
def cg_request_base_info(p, req):
    rewards.regen_stamina(p)
    return [('protos.GCRequestBaseInfo', {'base_info': rewards.base_info(p)})]


# ------------------------------------------------------------------ achievements
@on('CGRequestAchievementInfo')
def cg_request_achievement_info(p, req):
    cid = req.get('chunk_id', '')
    try:
        n = len(gamedata.load_guid(cid).get('starRewards', []))
    except Exception:
        n = 0
    return [('protos.GCRequestAchievementInfo', {
        'chunk_id': cid,
        'achievement_list': {'achievements': {}, 'have_stars': 0,
                             'box_states': [{'state': 0} for _ in range(n)]}})]


# ------------------------------------------------------------------ activities
OPEN_ACTIVITIES = [26]   # 26 = season pass (SeasonPassSettings.activityId)


@on('CGActivityList')
def cg_activity_list(p, req):
    now = int(time.time())
    year = 365 * 86400
    return [('protos.GCActivityList', {'infomap': {
        a: {'actid': a, 'status': 1, 'starttick': (now - 86400) * 1000, 'endtick': (now + year) * 1000,
            'remain_sec': year, 'step': 1} for a in OPEN_ACTIVITIES}})]


@on('CGGamePassLookup')
def cg_game_pass_lookup(p, req):
    return [('protos.GCGamePassLookup', {'game_pass': {'active_step': 1, 'level': 1, 'exp': 0}})]


@on('CGRequestScienceInfo')
def cg_request_science_info(p, req):
    return [('protos.GCRequestScienceInfo', {'sciences': gamedata.all_sciences()})]


# ------------------------------------------------------------------ storyline
STORY_ROOT = 'Hmm/Chunks/Levels/Storyline/Storyline'
HARD_ROOT = 'Hmm/Chunks/Levels/Storyline/HardStoryline'


def story_world_msg(p, hard):
    if hard:
        # hard mode opens once chapter 1 normal is cleared (handled by unlock_first=False + progress)
        return ('protos.GCHardStorylineWorldInfo', {'world': gamedata.storyline_world(
            HARD_ROOT, p.d['hard_story'], unlock_first=bool(p.d['story']))})
    return ('protos.GCStorylineWorldInfo', {'world': gamedata.storyline_world(STORY_ROOT, p.d['story'])})


def _complete(p, req, hard):
    key, root = ('hard_story', HARD_ROOT) if hard else ('story', STORY_ROOT)
    lid = req.get('level_id', '')
    import quests as _q
    before = _q.snapshot(p)
    st = p.d[key].setdefault(lid, {'passed': False, 'tasks': {}})
    msgs = []
    if req.get('passed'):
        first = not st['passed']
        msgs += rewards.grant(p, rewards.level_rewards(lid, first))
        msgs += team_pilot_exp(p, lid)
        st['passed'] = True
        for k, v in (req.get('task_complete') or {}).items():
            st['tasks'][str(k)] = st['tasks'].get(str(k), False) or bool(v)
    p.save()
    level = gamedata.find_level(root, lid, p.d[key]) or {'id': lid}
    name = 'protos.GCHardStorylineLevelComplete' if hard else 'protos.GCStorylineLevelComplete'
    p.d.pop('pending_level', None)
    if req.get('passed'):
        _q.bump(p, 'LEVEL')
        _q.bump(p, 'HARD_MAIN' if hard else 'MAIN')
    msgs += _q.finished_since(p, before)
    p.save()
    return msgs + [(name, {'level': level}), story_world_msg(p, hard)]


def team_pilot_exp(p, level_guid):
    """Give the level's outputPilotExp to the pilots of the combat team."""
    try:
        amount = int(gamedata.load_guid_partial(level_guid).get('outputPilotExp', 0))
    except Exception:
        amount = 0
    if amount <= 0:
        return []
    d = p.d
    team = next((t for t in d['teams'] if t['name'] == d.get('combat_team')), d['teams'][0])
    ids = {m['mecha_instance_id'] for m in team['members']}
    out = []
    for m in d['mechas']:
        if m['instance_id'] in ids and m.get('pilot_instance_id'):
            pl = next((x for x in d['pilots'] if x['instance_id'] == m['pilot_instance_id']), None)
            if pl:
                rewards.add_pilot_exp(pl, amount, max_level=d['level'] + 10)
                out.append(('protos.GCPilotInfo', {'pilot_info': pl}))
    return out


@on('CGStorylineLevelComplete')
def cg_story_complete(p, req):
    return _complete(p, req, False)


@on('CGHardStorylineLevelComplete')
def cg_hard_story_complete(p, req):
    return _complete(p, req, True)


@on('CGStorylineLevelStart', 'CGHardStorylineLevelStart')
def cg_story_start(p, req):
    hard = 'Hard' in req.get('_name', '')
    name = 'protos.GCHardStorylineLevelStart' if hard else 'protos.GCStorylineLevelStart'
    lid = req.get('level_id', '')
    try:
        cost = int(gamedata.load_guid_partial(lid).get('staminaRequirement', 0))
    except Exception:
        cost = 0
    rewards.regen_stamina(p)
    w = p.d['wallet']
    if w.get('stamina', 0) < cost:
        return [(name, {'error': 1, 'errmsg': 'stamina', 'level_id': lid})]
    import quests as _q
    before = _q.snapshot(p)
    w['stamina'] -= cost
    _q.bump(p, 'STAMINA', cost)
    p.d['pending_level'] = {'id': lid, 'cost': cost}
    p.save()
    return _q.finished_since(p, before) + [('protos.GCWalletInfo', {'wallet': w}),
            ('protos.GCUserBaseInfo', {'base_info': rewards.base_info(p)}),
            (name, {'chapter_id': req.get('chapter_id', ''), 'level_id': lid})]



@on('CGChangeCombatTeam')
def cg_change_combat_team(p, req):
    name = req.get('combat_team_id', '')
    # dummy/fixed teams (tower defense, special stages) also send their name ("A"): only keep real teams,
    # otherwise GCUserBaseInfo.combat_team points to a missing team and the main window crashes
    if any(t['name'] == name for t in p.d['teams']):
        p.d['combat_team'] = name
        p.save()
    return [('protos.GCChangeCombatTeam', {'combat_team_id': name})]


# ------------------------------------------------------------------ mecha / pilot upgrades
def _find(lst, iid):
    return next((x for x in lst if x['instance_id'] == iid), None)


def _rows(path):
    return {r['level']: r for r in gamedata.load_path(path)['Main']}


@on('CGMechaLevelUp')
def cg_mecha_level_up(p, req):
    d, w = p.d, p.d['wallet']
    m = _find(d['mechas'], req.get('mecha_sn'))
    if m is None:
        return [('protos.GCMechaLevelUp', {'error': 1, 'errmsg': 'no mecha', 'mecha_sn': req.get('mecha_sn', 0)})]
    rows = _rows('Hmm/Records/MechaLevelRecord')
    ups = 0
    for _ in range(max(1, req.get('up_count', 1))):
        r = rows.get(m['level'])
        if r is None or m['level'] + 1 not in rows or m['level'] >= d['level']:
            break
        exp, cash = int(r.get('levelUpExp', 0)), int(r.get('levelUpCash', 0))
        if w.get('mecha_exp', 0) < exp or w.get('cash', 0) < cash:
            break
        w['mecha_exp'] -= exp
        w['cash'] -= cash
        m['level'] += 1
        ups += 1
    if not ups:
        return [('protos.GCMechaLevelUp', {'error': 1, 'errmsg': '材料或等级不足', 'mecha_sn': m['instance_id']})]
    attrs = gamedata.mecha_attributes(m['level'])
    m.update(attrs, combat_num=gamedata.combat_num(attrs))
    import quests as _q
    fin = _q.record(p, 'UP_MECHA', ups)
    p.save()
    return fin + [('protos.GCMechaInfo', {'mecha_info': m}), ('protos.GCWalletInfo', {'wallet': w}),
            ('protos.GCMechaLevelUp', {'mecha_sn': m['instance_id']})]


@on('CGPilotLevelUp')
def cg_pilot_level_up(p, req):
    d, w = p.d, p.d['wallet']
    pl = _find(d['pilots'], req.get('pilot_sn'))
    if pl is None:
        return [('protos.GCPilotLevelUp', {'error': 1, 'errmsg': 'no pilot', 'pilot_sn': req.get('pilot_sn', 0)})]
    rows = _rows('Hmm/Records/Pilot/PilotLevelAttributeRecord')
    r = rows.get(pl['level'])
    if r is None or pl['level'] + 1 not in rows or pl['level'] >= d['level']:
        return [('protos.GCPilotLevelUp', {'error': 1, 'errmsg': '已达等级上限', 'pilot_sn': pl['instance_id']})]
    need = max(0, int(r.get('levelUpExp', 0)) - pl.get('exp', 0))
    cash = int(r.get('levelUpCash', 0))
    if w.get('pilot_exp', 0) < need or w.get('cash', 0) < cash:
        return [('protos.GCPilotLevelUp', {'error': 1, 'errmsg': '材料不足', 'pilot_sn': pl['instance_id']})]
    w['pilot_exp'] -= need
    w['cash'] -= cash
    pl['level'] += 1
    pl['exp'] = 0
    pl.update(gamedata.pilot_attributes(pl['level']))
    import quests as _q
    fin = _q.record(p, 'PILOT_EXP', need)
    p.save()
    return fin + [('protos.GCPilotInfo', {'pilot_info': pl}), ('protos.GCWalletInfo', {'wallet': w}),
            ('protos.GCPilotLevelUp', {'pilot_sn': pl['instance_id']})]


# ------------------------------------------------------------------ gacha
import gacha  # noqa: E402


def add_mecha(p, guid, level=1):
    iid = max([m['instance_id'] for m in p.d['mechas']] + [999]) + 1
    m = _new_mecha(guid, iid, level)
    m['is_new'] = True
    p.d['mechas'].append(m)
    return ('protos.GCMechaInfo', {'mecha_info': m})


def add_pilot(p, guid, level=1):
    iid = max([x['instance_id'] for x in p.d['pilots']] + [1999]) + 1
    x = _new_pilot(guid, iid, level)
    p.d['pilots'].append(x)
    return ('protos.GCPilotInfo', {'pilot_info': x})


@on('CGNeoLotteryGlobalInfo')
def cg_lottery_global(p, req):
    return [('protos.GCNeoLotteryGlobalInfo', gacha.global_info(p))]


@on('CGNeoLotteryInfo')
def cg_lottery_info(p, req):
    return [('protos.GCNeoLotteryInfo', {'info': gacha.lottery_info(p, req.get('lottery_id', ''))})]


@on('CGNeoLotteryStart')
def cg_lottery_start(p, req):
    lid, num = req.get('lottery_id', ''), max(1, req.get('lottery_num', 1))
    err, msgs = gacha.start(p, lid, num, lambda g: add_mecha(p, g), lambda g: add_pilot(p, g))
    if err:
        return [('protos.GCNeoLotteryStart', {'error': 1, 'errmsg': err, 'lottery_id': lid})]
    fin = quests.record(p, 'LOTTERY', num)
    p.save()
    return msgs + fin + [('protos.GCNeoLotteryStart', {'lottery_id': lid})]


# theme (event) lotteries: same pools, wrapped in the *Theme* messages (Kestrel 限定UP, themeId 1000)
@on('CGNeoLotteryThemeInfo')
def cg_lottery_theme_info(p, req):
    tid = req.get('theme_id', 0)
    return [('protos.GCNeoLotteryThemeInfo', {'info': gacha.lottery_info(p, req.get('lottery_id', '')), 'theme_id': tid})]


@on('CGNeoLotteryThemeStart')
def cg_lottery_theme_start(p, req):
    lid, num, tid = req.get('lottery_id', ''), max(1, req.get('lottery_num', 1)), req.get('theme_id', 0)
    err, msgs = gacha.start(p, lid, num, lambda g: add_mecha(p, g), lambda g: add_pilot(p, g))
    if err:
        return [('protos.GCNeoLotteryThemeStart', {'error': 1, 'errmsg': err, 'lottery_id': lid, 'theme_id': tid})]
    msgs = [('protos.GCNeoLotteryThemeInfo', {'info': d['info'], 'theme_id': tid}) if n == 'protos.GCNeoLotteryInfo'
            else (n, d) for n, d in msgs]
    fin = quests.record(p, 'LOTTERY', num)
    p.save()
    return msgs + fin + [('protos.GCNeoLotteryThemeStart', {'lottery_id': lid, 'theme_id': tid})]


# ------------------------------------------------------------------ shops
import shop  # noqa: E402


@on('CGShopInfo')
def cg_shop_info(p, req):
    return [('protos.GCShopInfo', {'shop_info': shop.shop_info(p, req.get('shop_id', 0))})]


@on('CGShopBuyItem')
def cg_shop_buy(p, req):
    sid = req.get('shop_id', 0)
    err, msgs = shop.buy(p, sid, req.get('shelf_id', 0), req.get('buy_num', 1), req.get('currency_pair_idx', 1))
    if err:
        return [('protos.GCShopBuyItem', {'error': 1, 'errmsg': err})]
    msgs += quests.record(p, 'SHOPPING', 1)
    p.save()
    return msgs + [('protos.GCShopInfo', {'shop_info': shop.shop_info(p, sid)}),
                   ('protos.GCShopBuyItem', {})]


# ------------------------------------------------------------------ quests
import quests  # noqa: E402


@on('CGRequestMainTask')
def cg_main_task(p, req):
    return [('protos.GCRequestMainTask', {'task_list': quests.task_list(p, 'Main')})]


@on('CGMainTaskSegment')
def cg_main_segment(p, req):
    q = quests.state(p)
    return [('protos.GCMainTaskSegment', {'id': quests.current_segment(p),
                                          'rewards': {int(k): True for k, v in q['seg_rewards'].items() if v}})]


@on('CGMainTaskSegmentInfo')
def cg_main_segment_info(p, req):
    sid = req.get('segment_id', 1)
    segs = quests.main_segments()
    qs = {}
    if 1 <= sid <= len(segs):
        qs = {x['id']: quests.task_data(p, x['id'], 'total')['state'] for x in segs[sid - 1]['quests']}
    return [('protos.GCMainTaskSegmentInfo', {'segment_id': sid, 'quests': qs})]


def _claim_reply(err, msgs, reply, extra=None):
    body = dict(extra or {})
    if err:
        body.update(error=1, errmsg=err)
        return [('protos.GCItemTips', {'items': []}), (reply, body)]
    return msgs + [(reply, body)]


@on('CGMainTaskGetReward')
def cg_main_claim(p, req):
    err, msgs = quests.claim(p, req.get('id', 0), 'Main')
    return _claim_reply(err, msgs, 'protos.GCMainTaskGetReward')


@on('CGMainTaskSegmentGetReward')
def cg_main_segment_claim(p, req):
    err, msgs = quests.claim_segment(p, req.get('segment_id', 0))
    return _claim_reply(err, msgs, 'protos.GCMainTaskSegmentGetReward', {'segment_id': req.get('segment_id', 0)})


@on('CGRequestDailyTask')
def cg_daily_task(p, req):
    return [('protos.GCRequestDailyTask', {'task_list': quests.task_list(p, 'Daily'),
                                           'remain_refresh_time': quests.secs_to_next_day()})]


@on('CGRequestWeekTask')
def cg_week_task(p, req):
    return [('protos.GCRequestWeekTask', {'task_list': quests.task_list(p, 'Weekly'),
                                          'remain_refresh_time': quests.secs_to_next_week()})]


@on('CGRequestConditionTask')
def cg_condition_task(p, req):
    return [('protos.GCRequestConditionTask', {'task_list': quests.task_list(p, 'Condition')})]


@on('CGDailyTaskGetReward')
def cg_daily_claim(p, req):
    err, msgs = quests.claim(p, req.get('id', 0), 'Daily')
    return _claim_reply(err, msgs, 'protos.GCDailyTaskGetReward')


@on('CGWeekTaskGetReward')
def cg_week_claim(p, req):
    err, msgs = quests.claim(p, req.get('id', 0), 'Weekly')
    return _claim_reply(err, msgs, 'protos.GCWeekTaskGetReward')


@on('CGDailyTaskGetActReward')
def cg_daily_act(p, req):
    err, msgs = quests.claim_act(p, 'Daily', req.get('reward_idx', 0))
    return _claim_reply(err, msgs, 'protos.GCDailyTaskGetActReward', {'reward_idx': req.get('reward_idx', 0)})


@on('CGWeekTaskGetActReward')
def cg_week_act(p, req):
    err, msgs = quests.claim_act(p, 'Weekly', req.get('reward_idx', 0))
    return _claim_reply(err, msgs, 'protos.GCWeekTaskGetActReward', {'reward_idx': req.get('reward_idx', 0)})


@on('CGTaskOneKeyGetReward')
def cg_task_one_key(p, req):
    t = req.get('task_type', 0)
    name = {1: 'Main', 2: 'Daily', 3: 'Weekly', 5: 'Condition'}.get(t)
    msgs = quests.claim_all(p, name) if name else [('protos.GCItemTips', {'items': []})]
    p.save()
    return msgs + [('protos.GCTaskOneKeyGetReward', {'task_type': t})]



def _unit_reward(p, guid, is_mecha):
    """New unit -> unlock it; already owned -> its token (same rule as the gacha)."""
    owned = {u['id'] for u in (p.d['mechas'] if is_mecha else p.d['pilots'])}
    if guid not in owned:
        msg = add_mecha(p, guid) if is_mecha else add_pilot(p, guid)
        return {'id': guid, 'type': rewards.T_MECHA if is_mecha else rewards.T_PILOT, 'num': 1}, [msg]
    tok = gacha._tokens().get(guid)
    if not tok:
        return {'id': guid, 'type': rewards.T_MECHA if is_mecha else rewards.T_PILOT, 'num': 1}, []
    items = p.d.setdefault('items', {})
    items[tok] = items.get(tok, 0) + 1
    return ({'id': tok, 'type': rewards.T_MECHA_TOKEN if is_mecha else rewards.T_PILOT_TOKEN, 'num': 1},
            [('protos.GCItemInfo', {'item_info': rewards.bag_item(p, tok)})])


rewards.UNIT_HOOK = _unit_reward


# ------------------------------------------------------------------ items / stamina
@on('CGUseItem')
def cg_use_item(p, req):
    guid, n = req.get('item_id', ''), max(1, req.get('count', 1))
    items = p.d.setdefault('items', {})
    reply = ('protos.GCUseItem', {'item_id': guid, 'count': n})
    if items.get(guid, 0) < n:
        return [('protos.GCUseItem', {'error': 1, 'errmsg': '道具不足', 'item_id': guid, 'count': n})]
    try:
        chunk = gamedata.load_guid_partial(guid)
    except Exception:
        chunk = {}
    bags = chunk.get('droppedBagId') or []
    chosen = req.get('required_items') or []
    if not bags and not chosen:
        return [('protos.GCUseItem', {'error': 1, 'errmsg': '该道具无法使用', 'item_id': guid, 'count': n})]
    items[guid] -= n
    if chosen:      # optional treasure: the player picked droppables (guid + count)
        msgs = rewards.grant_guids(p, [(c['id'], c.get('count', 1)) for c in chosen])
    else:
        drop = {}
        for _ in range(n):
            for b in bags:
                for did, k in rewards.roll_bag(b):
                    drop[did] = drop.get(did, 0) + k
        msgs = rewards.grant(p, list(drop.items()))
    msgs.append(('protos.GCItemInfo', {'item_info': rewards.bag_item(p, guid)}))
    p.save()
    return msgs + [reply]


def _stamina_settings():
    return gamedata.load_path('Hmm/Chunks/Settings/StaminaSettings')


@on('CGBuyStamina')
def cg_buy_stamina(p, req):
    import shop as _shop
    st = p.d.setdefault('stamina_buy', {})
    if st.get('day') != _shop.day_key():
        st['day'], st['count'] = _shop.day_key(), 0
    infos = _stamina_settings()['buyInfos']
    k = st['count']
    if k >= len(infos):
        return [('protos.GCBuyStamina', {'error': 1, 'errmsg': '今日购买次数已用完', 'buy_count': k})]
    cost, rec = infos[k]['cost'], infos[k]['recoverAmount']
    w = p.d['wallet']
    if w.get('free_diamond', 0) < cost:
        return [('protos.GCBuyStamina', {'error': 1, 'errmsg': '钻石不足', 'buy_count': k})]
    w['free_diamond'] -= cost
    w['stamina'] = w.get('stamina', 0) + rec
    st['count'] = k + 1
    w['buy_stamina_count'] = st['count']
    p.save()
    return [('protos.GCWalletInfo', {'wallet': w}), ('protos.GCUserBaseInfo', {'base_info': rewards.base_info(p)}),
            ('protos.GCBuyStamina', {'buy_count': st['count'], 'stamina': w['stamina']})]


@on('CGStaminaRecieveRequest')
def cg_stamina_receive(p, req):
    import shop as _shop
    idx = req.get('id', 0)
    slots = _stamina_settings()['timeSettings']
    got = p.d.setdefault('stamina_free', {})
    if got.get('day') != _shop.day_key():
        got.clear(); got['day'] = _shop.day_key()
    if not (0 <= idx < len(slots)) or got.get(str(idx)):
        return [('protos.GCItemTips', {'items': []}),
                ('protos.GCStaminaRecieveRequest', {'error': 1, 'errmsg': slots and '已领取' or 'invalid'})]
    lt = time.localtime()
    h = lt.tm_hour + lt.tm_min / 60.0
    sl = slots[idx]
    start, end = sl['startHour'] + sl['startMinute'] / 60.0, sl['endHour'] + sl['endMinute'] / 60.0
    if not (start <= h < end or start <= h + 24 < end):
        return [('protos.GCItemTips', {'items': []}), ('protos.GCStaminaRecieveRequest', {'error': 1, 'errmsg': '不在领取时间'})]
    got[str(idx)] = True
    msgs = rewards.grant(p, rewards.roll_bag(sl['recoverItemDroppedId']))
    p.d['base_received'] = p.d.get('base_received', [])
    p.save()
    return msgs + [('protos.GCStaminaRecieveRequest', {})]


# ------------------------------------------------------------------ mail
def _mails(p):
    d = p.d
    mails = d.setdefault('mails', [])
    if not d.get('welcome_mail_sent'):
        d['welcome_mail_sent'] = True
        att = []
        for path, n in CONFIG.get('welcome_mail', {}).get('attachments', {}).items():
            g = gamedata._by_path[path]
            att.append({'id': g, 'num': n, 'type': rewards.item_type(path)})
        wm = CONFIG.get('welcome_mail', {})
        mails.append({'oid': 'welcome-%d' % p.uid, 'title': wm.get('title', 'Welcome'),
                      'content': wm.get('content', ''), 'sender_name': wm.get('sender', 'Offline'),
                      'create_time': int(time.time() * 1000), 'delete_time': -1,
                      'isfetch': False, 'isread': False, 'attachments': att})
        p.save()
    return mails


def _mail(p, oid):
    return next((m for m in _mails(p) if m['oid'] == oid), None)


def _fetch(p, m):
    if m['isfetch'] or not m['attachments']:
        return []
    m['isfetch'] = True
    m['isread'] = True
    return rewards.grant_guids(p, [(a['id'], a['num']) for a in m['attachments']])


@on('CGMailList')
def cg_mail_list(p, req):
    return [('protos.GCMailList', {'mails': _mails(p)})]


@on('CGMailFetchAttachment')
def cg_mail_fetch(p, req):
    m = _mail(p, req.get('oid', ''))
    if m is None:
        return [('protos.GCMailFetchAttachment', {'error': 1, 'errmsg': 'no mail', 'oid': req.get('oid', '')})]
    msgs = _fetch(p, m)
    p.save()
    return msgs + [('protos.GCMailFetchAttachment', {'oid': m['oid'], 'isfetch': True})]


@on('CGOneKeyMailFetch')
def cg_mail_fetch_all(p, req):
    msgs, oids, tips = [], [], []
    for m in _mails(p):
        if not m['isfetch'] and m['attachments']:
            for n, o in _fetch(p, m):
                if n == 'protos.GCItemTips':
                    tips += o['items']
                else:
                    msgs.append((n, o))
            oids.append(m['oid'])
    p.save()
    return msgs + [('protos.GCItemTips', {'items': tips})] + [('protos.GCOneKeyMailFetch', {'oids': oids})]


@on('CGSetMailRead')
def cg_mail_read(p, req):
    m = _mail(p, req.get('oid', ''))
    if m:
        m['isread'] = bool(req.get('isread', True))
        p.save()
    return [('protos.GCSetMailRead', {'oid': req.get('oid', ''), 'isread': bool(req.get('isread', True))})]


@on('CGRemoveMail')
def cg_mail_remove(p, req):
    oid = req.get('oid', '')
    p.d['mails'] = [m for m in _mails(p) if m['oid'] != oid]
    p.save()
    return [('protos.GCRemoveMail', {'oid': oid})]


@on('CGRemoveMails')
def cg_mail_remove_many(p, req):
    oids = set(req.get('oids') or [])
    p.d['mails'] = [m for m in _mails(p) if m['oid'] not in oids]
    p.save()
    return [('protos.GCRemoveMails', {'oids': list(oids)})]



# ------------------------------------------------------------------ material stages
@on('CGMaterialWorldInfo')
def cg_material_world(p, req):
    return [('protos.GCMaterialWorldInfo', modes.material_world(p))]


@on('CGMaterialLevelStart')
def cg_material_start(p, req):
    lid = req.get('level_id', '')
    ch, conf = modes.find_material(lid)
    reply = {'chapter_id': req.get('chapter_id', ''), 'level_id': lid}
    if conf is None:
        return [('protos.GCMaterialLevelStart', dict(reply, error=1, errmsg='no level'))]
    cost = int(conf.get('staminaRequirement', 0) or 0)
    rewards.regen_stamina(p)
    w = p.d['wallet']
    if w.get('stamina', 0) < cost:
        return [('protos.GCMaterialLevelStart', dict(reply, error=1, errmsg='体力不足'))]
    if not modes.limit_ok(p, ch):
        return [('protos.GCMaterialLevelStart', dict(reply, error=1, errmsg='今日挑战次数已用完'))]
    before = quests.snapshot(p)
    w['stamina'] -= cost
    quests.bump(p, 'STAMINA', cost)
    p.save()
    return quests.finished_since(p, before) + [
        ('protos.GCWalletInfo', {'wallet': w}), ('protos.GCUserBaseInfo', {'base_info': rewards.base_info(p)}),
        ('protos.GCMaterialLevelStart', reply)]


@on('CGMaterialLevelComplete')
def cg_material_complete(p, req):
    lid = req.get('level_id', '')
    ch, conf = modes.find_material(lid)
    if conf is None:
        return [('protos.GCMaterialLevelComplete', {'error': 1, 'errmsg': 'no level'})]
    before = quests.snapshot(p)
    st = p.d.setdefault('material', {}).setdefault(lid, {'passed': False, 'times': 0})
    msgs = []
    doubled = False
    if req.get('passed'):
        first = not st['passed']
        got, doubled = modes.use_runs(p, ch, modes.roll(modes.level_drop_bags(lid, conf, first)))
        msgs += rewards.grant(p, got)
        msgs += team_pilot_exp(p, lid)
        st['passed'] = True
        st['times'] += 1
        sub = modes.MATERIAL_SUB.get(ch['type'])
        quests.bump(p, 'LEVEL')
        quests.bump(p, 'MATERIAL')
        if sub:
            quests.bump(p, 'MATERIAL:' + sub)
    msgs += quests.finished_since(p, before)
    p.save()
    level = modes.material_world(p)['world']['chapters'][ch['id']]['levels'][lid]
    return msgs + [('protos.GCMaterialLevelComplete', {'level': level, 'double_reward': doubled}),
                   ('protos.GCMaterialWorldInfo', modes.material_world(p))]


@on('CGMaterialSweep')
def cg_material_sweep(p, req):
    lid, times = req.get('stage_id') or req.get('level_id', ''), max(1, req.get('times', 1))
    ch, conf = modes.find_material(lid)
    reply = {'level_id': req.get('level_id', ''), 'stage_id': req.get('stage_id', ''), 'times': times}
    st = p.d.setdefault('material', {}).get(lid, {})
    if conf is None or not st.get('passed'):
        return [('protos.GCMaterialSweep', dict(reply, error=1, errmsg='未通关'))]
    cost = int(conf.get('staminaRequirement', 0) or 0) * times
    rewards.regen_stamina(p)
    w = p.d['wallet']
    if w.get('stamina', 0) < cost:
        return [('protos.GCMaterialSweep', dict(reply, error=1, errmsg='体力不足'))]
    if not modes.limit_ok(p, ch, times):
        return [('protos.GCMaterialSweep', dict(reply, error=1, errmsg='今日挑战次数已用完'))]
    before = quests.snapshot(p)
    w['stamina'] -= cost
    quests.bump(p, 'STAMINA', cost)
    infos, all_items = [], []
    any_double = False
    for _ in range(times):
        got, dbl = modes.use_runs(p, ch, modes.roll(modes.level_drop_bags(lid, conf, False)))
        any_double = any_double or dbl
        all_items += got
        dmap = rewards.droppables()
        infos.append({'item_abstract_info': [{'id': dmap[d]['guid'], 'type': dmap[d]['type'], 'num': n}
                                             for d, n in got if d in dmap]})
        quests.bump(p, 'MATERIAL')
        sub = modes.MATERIAL_SUB.get(ch['type'])
        if sub:
            quests.bump(p, 'MATERIAL:' + sub)
    msgs = [m for m in rewards.grant(p, all_items) if m[0] != 'protos.GCItemTips']
    st['times'] = st.get('times', 0) + times
    msgs += quests.finished_since(p, before)
    p.save()
    return msgs + [('protos.GCMaterialSweep', dict(reply, sweep_infos=infos, double_reward=any_double)),
                   ('protos.GCMaterialWorldInfo', modes.material_world(p))]


# ------------------------------------------------------------------ tower
@on('CGTowerWorldInfo')
def cg_tower_world(p, req):
    return [('protos.GCTowerWorldInfo', modes.tower_world(p, req.get('type', 0)))]


@on('CGTowerChapterInfo')
def cg_tower_chapter(p, req):
    ch = modes.tower_chapter(p, req.get('chapter_id', ''))
    if ch is None:
        return [('protos.GCTowerChapterInfo', {'error': 1, 'errmsg': 'no chapter'})]
    return [('protos.GCTowerChapterInfo', {'chapter': ch})]


@on('CGTowerWorldWindow')
def cg_tower_window(p, req):
    # no "rush" (auto-climb) window offline: start == end == 0
    return [('protos.GCTowerWorldWindow', {'chapter_id': req.get('chapter_id', ''),
                                           'start_floor_number': 0, 'end_floor_number': 0,
                                           'last_battle_time': p.d.get('tower', {}).get('last_time', 0)})]


@on('CGTowerLevelStart')
def cg_tower_start(p, req):
    cid, lid = req.get('chapter_id', ''), req.get('level_id', '')
    reply = {'chapter_id': cid, 'level_id': lid}
    ch, period = modes.find_tower(cid)
    if ch is None:
        return [('protos.GCTowerLevelStart', dict(reply, error=1, errmsg='no chapter'))]
    idx = next((i for i, (l, _) in enumerate(ch['levels']) if l == lid), None)
    if idx is None or not modes.tower_level(p, ch, period, idx)['unlocked']:
        return [('protos.GCTowerLevelStart', dict(reply, error=1, errmsg='关卡未解锁'))]
    p.d['pending_tower'] = reply
    p.save()
    return [('protos.GCTowerLevelStart', reply)]


@on('CGTowerBattleStart', 'CGTowerBattleEnd')
def cg_tower_battle(p, req):
    name = req['_name'].replace('CG', 'GC', 1)
    return [(name, dict(p.d.get('pending_tower') or {}))]


@on('CGTowerLevelComplete')
def cg_tower_complete(p, req):
    cid, lid = req.get('chapter_id', ''), req.get('level_id', '')
    ch, period = modes.find_tower(cid)
    idx = None if ch is None else next((i for i, (l, _) in enumerate(ch['levels']) if l == lid), None)
    if idx is None:
        return [('protos.GCTowerLevelComplete', {'error': 1, 'errmsg': 'no level', 'chapter_id': cid})]
    before = quests.snapshot(p)
    prog = modes._tower_prog(p, period)
    st = prog.setdefault(lid, {'passed': False, 'tasks': {}, 'times': 0})
    msgs = []
    if req.get('passed'):
        first = not st['passed']
        conf = ch['levels'][idx][1]
        if first:
            msgs += rewards.grant(p, modes.roll(modes.level_drop_bags(lid, conf, True)))
        msgs += team_pilot_exp(p, lid)
        st['passed'] = True
        st['times'] = st.get('times', 0) + 1
        new_stars = 0
        for k, v in (req.get('task_complete') or {}).items():
            if v and not st['tasks'].get(str(k)):
                new_stars += 1
            st['tasks'][str(k)] = st['tasks'].get(str(k), False) or bool(v)
        tower = p.d['tower']
        tower['last_time'] = int(req.get('time', 0))
        quests.bump(p, 'LEVEL')
        quests.bump(p, 'TOWER')
        if new_stars:
            quests.bump(p, 'TOWER_STAGE_STAR', new_stars)
    p.d.pop('pending_tower', None)
    msgs += quests.finished_since(p, before)
    p.save()
    return msgs + [('protos.GCUserBaseInfo', {'base_info': rewards.base_info(p)}),
                   ('protos.GCTowerLevelComplete', {'level': modes.tower_level(p, ch, period, idx),
                                                     'chapter_id': cid})]


@on('CGTowerChapterTaskReward')
def cg_tower_task_reward(p, req):
    cid, point = req.get('chapter_id', ''), int(req.get('point', 0))
    ch, period = modes.find_tower(cid)
    t = modes.tower_state(p)
    claimed = (t['period_rewards'] if period else t['rewards']).setdefault(cid, {})
    done = lambda: {'task_rewards': {int(k): True for k, v in claimed.items() if v}}
    if ch is None or point not in ch['rewards'] or claimed.get(str(point)):
        return [('protos.GCTowerChapterTaskReward', dict(done(), error=1, errmsg='invalid'))]
    if period:
        ok = sum(1 for i in range(len(ch['levels'])) if modes.tower_level(p, ch, True, i)['passed']) >= point
    else:
        ok = modes.main_floor(p) >= point
    if not ok:
        return [('protos.GCTowerChapterTaskReward', dict(done(), error=1, errmsg='未达成'))]
    claimed[str(point)] = True
    msgs = rewards.grant(p, modes.roll([ch['rewards'][point]]))
    p.save()
    return msgs + [('protos.GCTowerChapterTaskReward', done())]


@on('CGTowerPeriodInfo')
def cg_tower_period(p, req):
    return [('protos.GCTowerPeriodInfo', modes.tower_period_info(p))]


@on('CGTowerSelectFeatures')
def cg_tower_select_features(p, req):
    t = modes.tower_state(p)
    t['period_features'] = {str(k): bool(v) for k, v in (req.get('select_features') or {}).items()}
    t['period_orders'] = {str(k): int(v) for k, v in (req.get('orders') or {}).items()}
    p.save()
    return [('protos.GCTowerSelectFeatures', {'select_features': {int(k): v for k, v in t['period_features'].items()}})]


@on('CGTowerSelectLevel')
def cg_tower_select_level(p, req):
    t = modes.tower_state(p)
    t['period_select'][str(int(req.get('level', 0)))] = int(req.get('type', 0))
    p.save()
    return [('protos.GCTowerSelectLevel', {'chapter_id': req.get('chapter_id', ''),
                                           'select_levels': {int(k): v for k, v in t['period_select'].items()}})]


@on('CGTowerFinalDropped')
def cg_tower_final(p, req):
    t = modes.tower_state(p)
    msgs = []
    bag = modes.tower_conf()['period_tower'].get('finalDropped')
    if not t['period_final'] and bag:
        t['period_final'] = True
        msgs = rewards.grant(p, modes.roll([bag]))
        p.save()
    return msgs + [('protos.GCTowerFinalDropped', {'chapter_id': req.get('chapter_id', '')})]


# ------------------------------------------------------------------ first-charge bonus (free offline)
FIRST_CHARGE_ROOT = 'Hmm/Chunks/FirstChargeBonus/FirstChargeBonusChunk'


def _first_charge(p):
    fc = p.d.setdefault('first_charge', {})
    fc.setdefault('day0', quests.day_key())     # offline: counts as "charged" from first contact
    fc.setdefault('claimed', {})
    fc.setdefault('unlock', False)
    fc.setdefault('purchase', False)
    bags = gamedata.load_path(FIRST_CHARGE_ROOT)['rewards']
    cur = min(len(bags), quests.day_key() - fc['day0'] + 1)
    state = {i: bool(fc['claimed'].get(str(i))) for i in range(1, len(bags) + 1)}
    info = {'is_first_charge': True, 'reward_state': state, 'current_index': cur,
            'show_on_first_main_screen_after_unlock': fc['unlock'],
            'show_on_first_main_screen_after_purchase': fc['purchase'],
            'completed': all(state.values())}
    return fc, bags, info


@on('CGFirstChargeBonusInfo')
def cg_first_charge_info(p, req):
    _, _, info = _first_charge(p)
    p.save()
    return [('protos.GCFirstChargeBonusInfo', {'info': info})]


@on('CGFirstChargeBonusShowPopup')
def cg_first_charge_popup(p, req):
    fc, _, _ = _first_charge(p)
    fc['unlock'] = bool(req.get('show_on_first_main_screen_after_unlock'))
    fc['purchase'] = bool(req.get('show_on_first_main_screen_after_purchase'))
    p.save()
    return [('protos.GCFirstChargeBonusShowPopup', {'show_on_first_main_screen_after_unlock': fc['unlock'],
                                                     'show_on_first_main_screen_after_purchase': fc['purchase']})]


@on('CGFirstChargeBonusClaimReward')
def cg_first_charge_claim(p, req):
    fc, bags, info = _first_charge(p)
    day = int(req.get('day_index', 0))
    days = [d for d in range(1, info['current_index'] + 1) if not fc['claimed'].get(str(d))] if day == -1 \
        else ([day] if 1 <= day <= info['current_index'] and not fc['claimed'].get(str(day)) else [])
    if not days:
        return [('protos.GCFirstChargeBonusClaimReward', {'error': 1, 'errmsg': '不可领取',
                                                          'reward_state': {'day_index': day, 'claimed': False}})]
    for d in days:
        fc['claimed'][str(d)] = True
    msgs = rewards.grant(p, modes.roll([bags[d - 1] for d in days]))
    _, _, info = _first_charge(p)
    p.save()
    return msgs + [('protos.GCFirstChargeBonusInfo', {'info': info}),
                   ('protos.GCFirstChargeBonusClaimReward', {'reward_state': {'day_index': days[-1], 'claimed': True}})]


# ------------------------------------------------------------------ 战情搜索 (bounty)
import bounty  # noqa: E402


@on('CGBountyInfo')
def cg_bounty_info(p, req):
    msg = bounty.info_msg(p)
    p.save()
    return [msg]


@on('CGScanOrAnalysis')
def cg_bounty_scan(p, req):
    opt = int(req.get('opt_type', 1))
    err = bounty.scan(p, req.get('spawn') or {}) if opt == 1 else bounty.analyse(p)
    p.save()
    reply = {'opt_type': opt}
    if err:
        reply.update(error=1, errmsg=err)
    return [bounty.info_msg(p), ('protos.GCScanOrAnalysis', reply)]


def _bounty_reply(p, name, err, msgs, extra=None):
    p.save()
    reply = dict(extra or {})
    if err:
        reply.update(error=1, errmsg=err)
    return msgs + [bounty.info_msg(p), (name, reply)]


@on('CGBountyLevelAttack')
def cg_bounty_attack(p, req):
    before = quests.snapshot(p)
    err, msgs = bounty.level_attack(p)
    return _bounty_reply(p, 'protos.GCBountyLevelAttack', err, msgs + quests.finished_since(p, before))


@on('CGBountyAnswerQuest')
def cg_bounty_quest(p, req):
    before = quests.snapshot(p)
    err, msgs = bounty.answer_quest(p)
    return _bounty_reply(p, 'protos.GCBountyAnswerQuest', err, msgs + quests.finished_since(p, before))


@on('CGBountyGetReward')
def cg_bounty_reward(p, req):
    before = quests.snapshot(p)
    err, msgs = bounty.get_reward(p)
    return _bounty_reply(p, 'protos.GCBountyGetReward', err, msgs + quests.finished_since(p, before))


@on('CGBountyEventSelect')
def cg_bounty_event_select(p, req):
    before = quests.snapshot(p)
    eid, sel = req.get('event_id', ''), int(req.get('selection', 0))
    err, msgs, nxt = bounty.event_select(p, eid, sel)
    return _bounty_reply(p, 'protos.GCBountyEventSelect', err, msgs + quests.finished_since(p, before),
                         {'event_id': eid, 'selection': sel, 'next': nxt})


@on('CGBountyEventAttack')
def cg_bounty_event_attack(p, req):
    before = quests.snapshot(p)
    eid, win = req.get('event_id', ''), bool(req.get('is_win'))
    err, msgs, nxt = bounty.event_attack(p, eid, win)
    return _bounty_reply(p, 'protos.GCBountyEventAttack', err, msgs + quests.finished_since(p, before),
                         {'event_id': eid, 'is_win': win, 'next': nxt})


# ------------------------------------------------------------------ 敌首追猎 (abyss)
import abyss  # noqa: E402


def _abyss(name, err=None, **data):
    if err:
        data.update(error=1, errmsg=err)
    return (name, data)


@on('CGAbyssCoverInfo')
def cg_abyss_cover(p, req):
    msg = abyss.cover_info(p)
    p.save()
    return [_abyss('protos.GCAbyssCoverInfo', **msg)]


@on('CGAbyssInfo')
def cg_abyss_info(p, req):
    msg = abyss.info(p)
    p.save()
    return [_abyss('protos.GCAbyssInfo', **msg)]


@on('CGAbyssStageGroupInfo')
def cg_abyss_group(p, req):
    return [_abyss('protos.GCAbyssStageGroupInfo', **abyss.group_info(p, int(req.get('type', 0))))]


@on('CGAbyssStart')
def cg_abyss_start(p, req):
    return [_abyss('protos.GCAbyssStart', abyss.start(p))]


@on('CGAbyssSaveStageScore')
def cg_abyss_save(p, req):
    before = quests.snapshot(p)
    err = abyss.save_score(p, req)
    p.save()
    return quests.finished_since(p, before) + [_abyss('protos.GCAbyssSaveStageScore', err)]


@on('CGAbyssTeamInfo')
def cg_abyss_team(p, req):
    msg = abyss.team_info(p)
    p.save()
    return [_abyss('protos.GCAbyssTeamInfo', **msg)]


@on('CGAbyssUpdateTeamInfo')
def cg_abyss_update_team(p, req):
    team = abyss.update_team(p, req.get('team_info') or {})
    p.save()
    return [_abyss('protos.GCAbyssUpdateTeamInfo', team_info=team)]


@on('CGAbyssChangeCombatTeam')
def cg_abyss_change_team(p, req):
    name = abyss.change_team(p, req.get('combat_team_id', ''))
    p.save()
    return [_abyss('protos.GCAbyssChangeCombatTeam', combat_team_id=name)]


@on('CGAbyssRewardReceive')
def cg_abyss_reward(p, req):
    err, msgs = abyss.claim_reward(p, int(req.get('reward_index', 0)))
    p.save()
    return msgs + [_abyss('protos.GCAbyssRewardReceive', err)]


@on('CGAbyssSwitchUltimate')
def cg_abyss_ultimate(p, req):
    err = abyss.switch_ultimate(p)
    p.save()
    return [_abyss('protos.GCAbyssSwitchUltimate', err)]


@on('CGAbyssRank')
def cg_abyss_rank(p, req):
    return [_abyss('protos.GCAbyssRank', **abyss.rank(p, req.get('level', 0)))]


# ------------------------------------------------------------------ 养成返还 (investment reward quests)
@on('CGRequestInvestmentRewardTask')
def cg_investment_tasks(p, req):
    secs, unlocked = quests.investment_list(p)
    return [('protos.GCRequestInvestmentRewardTask', {'task_list': secs, 'unlocked_lable_index': unlocked})]


@on('CGInvestmentRewardTaskGetReward')
def cg_investment_claim(p, req):
    err, msgs = quests.claim(p, req.get('id', 0), 'InvestmentReward')
    p.save()
    return _claim_reply(err, msgs, 'protos.GCInvestmentRewardTaskGetReward')


# ------------------------------------------------------------------ 游击战 (Neo Roguelike)
import roguelike  # noqa: E402


def _rg(name, err=None, **data):
    return _abyss('protos.' + name, err, **data)


@on('CGRogueWorldInfo')
def cg_rogue_world(p, req):
    msg = roguelike.info(p)
    p.save()
    return [_rg('GCRogueWorldInfo', **msg)]


@on('CGRogueChapterInfo')
def cg_rogue_chapter(p, req):
    c = roguelike.world_msg()['chapters']
    return [_rg('GCRogueChapterInfo', chapter=next(iter(c.values())))]


@on('CGRogueSelectCategory')
def cg_rogue_category(p, req):
    return [_rg('GCRogueSelectCategory')]


@on('CGRogueSelectMecha')
def cg_rogue_select_mecha(p, req):
    ids = [int(x) for x in req.get('mechas') or []]
    if roguelike.state(p)['run'] is None:
        roguelike.start_run(p, ids)
    else:
        roguelike.add_mechas(p, ids)
    p.save()
    return [_rg('GCRogueSelectMecha', mechas=ids)]


@on('CGRogueTeamUpdate')
def cg_rogue_team(p, req):
    team = roguelike.update_team(p, req.get('team') or {})
    p.save()
    return [_rg('GCRogueTeamUpdate', team=team)]


@on('CGRogueUpdateMecha')
def cg_rogue_update_mecha(p, req):
    roguelike.update_mechas(p, req.get('mechas'))
    p.save()
    return [_rg('GCRogueUpdateMecha')]


@on('CGRogueLevelStart')
def cg_rogue_level_start(p, req):
    err = roguelike.level_start(p, req)
    p.save()
    return [_rg('GCRogueLevelStart', err, chapter_id=req.get('chapter_id', ''), level_id=req.get('level_id', ''))]


@on('CGRogueLevelComplete')
def cg_rogue_level_complete(p, req):
    before = quests.snapshot(p)
    err, settle = roguelike.level_complete(p, req)
    p.save()
    data = {'chapter_id': req.get('chapter_id', ''),
            'level': {'id': req.get('level_id', ''), 'passed': bool(req.get('passed')), 'unlocked': True,
                      'has_opened': True}}
    if settle:
        data['settle_info'] = settle
    return quests.finished_since(p, before) + [_rg('GCRogueLevelComplete', err, **data)]


@on('CGRogueRequestSelectableItems')
def cg_rogue_selectable(p, req):
    run = roguelike.state(p)['run'] or {}
    return [_rg('GCRogueRequestSelectableItems', item_ids=run.get('choices', []), source_type=run.get('source', 0))]


@on('CGRogueSelectItem')
def cg_rogue_select_item(p, req):
    err = roguelike.select_item(p, req.get('item_id', 0))
    p.save()
    return [_rg('GCRogueSelectItem', err)]


@on('CGRogueRerollItem')
def cg_rogue_reroll(p, req):
    err, msgs = roguelike.reroll(p)
    p.save()
    run = roguelike.state(p)['run'] or {}
    return msgs + [_rg('GCRogueRerollItem', err, item_ids=[] if err else run.get('choices', []))]


@on('CGRogueExchangeRerollItem')
def cg_rogue_exchange(p, req):
    err, msgs = roguelike.exchange(p, req.get('count', 1))
    p.save()
    return msgs + [_rg('GCRogueExchangeRerollItem', err)]


@on('CGRogueEnd')
def cg_rogue_end(p, req):
    settle = roguelike.end(p)
    p.save()
    return [_rg('GCRogueEnd', **({'settle_info': settle} if settle else {}))]


@on('CGRogueSupport')
def cg_rogue_support(p, req):
    err = roguelike.special_node(p, req, roguelike.SUPPORT)
    p.save()
    run = roguelike.state(p)['run']
    sel = {k: {kk: vv for kk, vv in v.items() if kk != 'is_try'}
           for k, v in (roguelike._select_mechas(run) if run else {}).items()}
    return [_rg('GCRogueSupport', err, select_mechas=sel)]


@on('CGRogueRepair')
def cg_rogue_repair(p, req):
    err = roguelike.special_node(p, req, roguelike.REPAIR)
    p.save()
    return [_rg('GCRogueRepair', err)]


@on('CGRogueMod')
def cg_rogue_mod(p, req):
    err = roguelike.special_node(p, req, roguelike.MOD)
    p.save()
    return [_rg('GCRogueMod', err)]


@on('CGRogueFixed')
def cg_rogue_fixed(p, req):
    err = roguelike.special_node(p, req, roguelike.FIXED)
    p.save()
    return [_rg('GCRogueFixed', err)]


@on('CGRogueClaimReward')
def cg_rogue_claim(p, req):
    err, msgs = roguelike.claim_reward(p, req.get('score', 0))
    p.save()
    return msgs + [_rg('GCRogueClaimReward', err)]


# ------------------------------------------------------------------ 竞技场 (Arena, vs robots)
import arena  # noqa: E402


@on('CGArenaInfo')
def cg_arena_info(p, req):
    msg, msgs = arena.info(p, bool(req.get('enter_module')))
    p.save()
    return msgs + [_rg('GCArenaInfo', **msg)]


@on('CGArenaChallenge')
def cg_arena_challenge(p, req):
    err, team = arena.challenge(p, int(req.get('index', 0)))
    p.save()
    out = [_rg('GCArenaChallenge', err, **({'team': team} if team else {}))]
    if not err:
        out.insert(0, ('protos.GCItemInfo', {'item_info': rewards.bag_item(p, arena.ticket_guid())}))
    return out


@on('CGArenaChallengeComplete')
def cg_arena_complete(p, req):
    before = quests.snapshot(p)
    err, score, rank, msgs = arena.complete(p, req)
    p.save()
    if not msgs:   # the client waits for a GCItemTips before the result
        msgs = [('protos.GCItemTips', {'origin_id': arena.ORIGIN_BATTLE, 'items': []})]
    return msgs + quests.finished_since(p, before) + [_rg('GCArenaChallengeComplete', err, score=score, rank=rank)]


@on('CGArenaUpdateAttackTeam')
def cg_arena_attack_team(p, req):
    arena.update_team(p, 'attack', req.get('attack_team') or {})
    p.save()
    return [_rg('GCArenaUpdateAttackTeam')]


@on('CGArenaUpdateDefenceTeam')
def cg_arena_defence_team(p, req):
    arena.update_team(p, 'defence', req.get('defence_team') or {})
    p.save()
    return [_rg('GCArenaUpdateDefenceTeam')]


@on('CGArenaRefreshOpponent')
def cg_arena_refresh(p, req):
    err, msgs = arena.refresh(p, bool(req.get('free')))
    p.save()
    players = next((v for k, v in msgs if k == 'players'), [])
    return [m for m in msgs if m[0] != 'players'] + [_rg('GCArenaRefreshOpponent', err, players=players)]


@on('CGArenaBuyTicket')
def cg_arena_buy_ticket(p, req):
    err, msgs = arena.buy_ticket(p, bool(req.get('free')))
    p.save()
    return msgs + [_rg('GCArenaBuyTicket', err)]


@on('CGArenaBattleLog')
def cg_arena_log(p, req):
    return [_rg('GCArenaBattleLog', attack_record=arena.battle_log(p), defence_record=[])]


@on('CGArenaRankList')
def cg_arena_rank_list(p, req):
    return [_rg('GCArenaRankList', players=arena.rank_list(p))]


@on('CGArenaPlayerRank')
def cg_arena_player_rank(p, req):
    a = arena.state(p)
    r, n = arena.rank(p, a)
    return [_rg('GCArenaPlayerRank', rank=r, score=a['score'], player_count=n)]


# ------------------------------------------------------------------ 战场传奇 / 外传 (Gaiden: Kestrel event chapters)
GAIDEN_ROOT = 'Hmm/Chunks/Levels/Gaiden/Gaiden'


def _gaiden_state(p):
    return p.d.setdefault('gaiden', {'levels': {}, 'rewards': {}})


def gaiden_world(p):
    """Each chapter on its own: first level open, the rest after the previous one is passed."""
    st = _gaiden_state(p)
    root = gamedata.load_path(GAIDEN_ROOT)
    chapters = {}
    for ci, chref in enumerate(root.get('chapters', [])):
        cid = gamedata._ref(chref)
        ch = gamedata.load_guid(cid)
        levels, prev = {}, True
        for li, lvref in enumerate(ch.get('levels', [])):
            lid = gamedata._ref(lvref)
            ls = st['levels'].get(lid, {})
            passed = bool(ls.get('passed'))
            unlocked = prev or passed
            levels[lid] = {'id': lid, 'number': li + 1, 'unlocked': unlocked, 'passed': passed,
                           'has_opened': True, 'is_new': unlocked and not passed,
                           'challenge_times': ls.get('times', 0),
                           'task_complete': {int(k): v for k, v in ls.get('tasks', {}).items()}}
            prev = passed
        chapters[cid] = {'id': cid, 'number': ch.get('chapterId', ci + 1), 'levels': levels,
                         'unlocked': True, 'has_opened': True,
                         'task_rewards': {int(k): True for k in st['rewards'].get(cid, [])}}
    return {'chapters': chapters}


def gaiden_world_msg(p):
    return ('protos.GCGaidenWorldInfo', {'world': gaiden_world(p)})


def _gaiden_level_cost(lid):
    try:
        return int(gamedata.load_guid_partial(lid).get('staminaRequirement', 0))
    except Exception:
        return 0


@on('CGGaidenLevelStart')
def cg_gaiden_start(p, req):
    lid, cid = req.get('level_id', ''), req.get('chapter_id', '')
    cost = _gaiden_level_cost(lid)
    rewards.regen_stamina(p)
    w = p.d['wallet']
    if w.get('stamina', 0) < cost:
        return [('protos.GCGaidenLevelStart', {'error': 1, 'errmsg': '体力不足', 'level_id': lid, 'chapter_id': cid})]
    import quests as _q
    before = _q.snapshot(p)
    w['stamina'] -= cost
    if cost:
        _q.bump(p, 'STAMINA', cost)
    p.save()
    return _q.finished_since(p, before) + [('protos.GCWalletInfo', {'wallet': w}),
            ('protos.GCUserBaseInfo', {'base_info': rewards.base_info(p)}),
            ('protos.GCGaidenLevelStart', {'chapter_id': cid, 'level_id': lid})]


def _gaiden_level_msg(p, lid):
    for c in gaiden_world(p)['chapters'].values():
        if lid in c['levels']:
            return c['levels'][lid]
    return {'id': lid}


@on('CGGaidenLevelComplete')
def cg_gaiden_complete(p, req):
    import quests as _q
    lid = req.get('level_id', '')
    before = _q.snapshot(p)
    ls = _gaiden_state(p)['levels'].setdefault(lid, {'passed': False, 'tasks': {}, 'times': 0})
    msgs = []
    ev_before = event.completed_ids(p)
    if req.get('passed'):
        first = not ls['passed']
        msgs += rewards.grant(p, rewards.level_rewards(lid, first))
        msgs += event.extra_drop(p, lid)
        msgs += team_pilot_exp(p, lid)
        ls['passed'] = True
        ls['times'] = ls.get('times', 0) + 1
        for k, v in (req.get('task_complete') or {}).items():
            ls['tasks'][str(k)] = ls['tasks'].get(str(k), False) or bool(v)
        if _gaiden_level_cost(lid):
            _q.bump(p, 'LEVEL')
    if not msgs:
        msgs = [('protos.GCItemTips', {'items': []})]
    msgs += _q.finished_since(p, before) + event.notify_new(p, ev_before)
    p.save()
    return msgs + [('protos.GCGaidenLevelComplete', {'level': _gaiden_level_msg(p, lid)}), gaiden_world_msg(p)]


@on('CGGaidenChapterInfo')
def cg_gaiden_chapter_info(p, req):
    ch = gaiden_world(p)['chapters'].get(req.get('chapter_id', ''))
    if not ch:
        return [('protos.GCGaidenChapterInfo', {'error': 1, 'errmsg': 'no chapter'})]
    return [('protos.GCGaidenChapterInfo', {'chapter': ch})]


@on('CGReceiveGaidenChapterTaskReward')
def cg_gaiden_task_reward(p, req):
    cid, point = req.get('chapter_id', ''), int(req.get('point', 0))
    st = _gaiden_state(p)
    ch = gaiden_world(p)['chapters'].get(cid)
    got = st['rewards'].setdefault(cid, [])
    have = sum(1 for lv in (ch or {}).get('levels', {}).values() for v in lv['task_complete'].values() if v)
    conf = gamedata.load_guid(cid).get('chapterRewardSettings', {}).get('chapterRewards', []) if ch else []
    row = next((r for r in conf if r['chapterPointNum'] == point), None)
    if not row or point in got or have < point:
        return [('protos.GCReceiveGaidenChapterTaskReward', {'error': 1, 'errmsg': '条件不足',
                 'task_rewards': {int(k): True for k in got}})]
    items = []
    for b in row.get('droppedIds', []):
        items += rewards.roll_bag(b)
    got.append(point)
    msgs = rewards.grant(p, items)
    p.save()
    return msgs + [('protos.GCReceiveGaidenChapterTaskReward', {'task_rewards': {int(k): True for k in got}})]


@on('CGGaidenStageSweep')
def cg_gaiden_sweep(p, req):
    lid, cid, times = req.get('level_id', ''), req.get('chapter_id', ''), max(1, int(req.get('times', 1)))
    ls = _gaiden_state(p)['levels'].get(lid, {})
    cost = _gaiden_level_cost(lid) * times
    rewards.regen_stamina(p)
    w = p.d['wallet']
    base = {'level_id': lid, 'chapter_id': cid, 'times': times}
    if not ls.get('passed') or w.get('stamina', 0) < cost:
        return [('protos.GCGaidenStageSweep', dict(base, error=1, errmsg='体力不足'))]
    w['stamina'] -= cost
    infos, all_items = [], []
    dmap = rewards.droppables()
    for _ in range(times):
        it = rewards.level_rewards(lid, False)
        all_items += it
        infos.append({'item_abstract_info': [{'id': dmap[d]['guid'], 'type': dmap[d]['type'], 'num': n}
                                             for d, n in it if d in dmap]})
    msgs = rewards.grant(p, all_items)
    p.save()
    return msgs + [('protos.GCWalletInfo', {'wallet': w}),
                   ('protos.GCGaidenStageSweep', dict(base, sweep_infos=infos))]


# ------------------------------------------------------------------ Kestrel theme event (活动 1000001)
import event  # noqa: E402


def _ev(name, err=None, **data):
    if err:
        data.update(error=1, errmsg=err)
    return ('protos.' + name, data)


@on('CGBusinessActivityInfo')
def cg_business_activity_info(p, req):
    return [_ev('GCBusinessActivityInfo', is_open=True)]


@on('CGRequestExtraDropCount')
def cg_extra_drop_count(p, req):
    return [_ev('GCRequestExtraDropCount', count=event.extra_count(p))]


@on('CGRequestTaskTheme')
def cg_request_task_theme(p, req):
    tid = int(req.get('theme_id', 0))
    return [_ev('GCRequestTaskTheme', theme_id=tid, task_list=event.theme_tasks(p, tid))]


@on('CGTaskThemeComplete')
def cg_task_theme_complete(p, req):
    tid, qid = int(req.get('theme_id', 0)), int(req.get('task_id', 0))
    err, msgs = event.complete_task(p, tid, qid)
    p.save()
    return msgs + [_ev('GCTaskThemeComplete', err, theme_id=tid, task_id=qid)]


@on('CGFlopCardStageInfo')
def cg_flop_stage_info(p, req):
    info = event.flop_info(p)
    p.save()
    return [_ev('GCFlopCardStageInfo', **info)]


@on('CGFlopCard')
def cg_flop_card(p, req):
    err, card, msgs = event.flop(p, int(req.get('index', 0)))
    p.save()
    return msgs + [_ev('GCFlopCard', err, **({'card': card} if card else {}))]


@on('CGDropCard')
def cg_drop_card(p, req):
    err, card, msgs = event.drop(p, int(req.get('index', 0)))
    p.save()
    return msgs + [_ev('GCDropCard', err, **({'card': card} if card else {}))]


@on('CGNextCardStage')
def cg_next_card_stage(p, req):
    err = event.next_stage(p)
    p.save()
    f = event.flop_state(p)
    return [_ev('GCNextCardStage', err, stage_id=f['level'], level=f['level'])]


@on('CGCompleteReward')
def cg_flop_complete_reward(p, req):
    stage = int(req.get('stage_id', 0))
    err, msgs = event.complete_reward(p, stage)
    p.save()
    return msgs + [_ev('GCCompleteReward', err, stage_id=stage)]
