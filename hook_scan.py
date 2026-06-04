#!/usr/bin/env python3
'''HookScan — 第一屏吸引力自查工具.

分析 projects/ 下每个 README.md 的开头部分（标题 + 副标题 + 第一段），
检查它有没有在第一时间抓住路过的人。
不检查代码、不检查结构——只检查「打开这个页面的人，前三秒会不会停下来」。

用法：
  python3 hook_scan.py                  # 扫描全部项目
  python3 hook_scan.py -p steplens      # 只看特定项目
  python3 hook_scan.py --json           # JSON 格式输出
'''

import os
import re
import sys
import json

PROJECTS_DIR = os.path.join(os.path.dirname(__file__), '..')

# 钩子模式：第一段是否包含这些引发兴趣的信号
HOOK_PATTERNS = [
    # English hooks
    (r'[?？]', '以问句开场，引发好奇'),
    (r'Have you ever|How many times have you|What if', 'English: curiosity hook'),
    (r'Stop wast|Stop guessing|Stop using', 'English: urgency hook'),
    (r'The easiest way|The fastest way|The simplest', 'English: ease hook'),
    (r'You know that|You know the|Ever wished', 'English: empathy hook'),
    (r'Instead of|Rather than|Tired of', 'English: contrast hook'),
    (r'Here.s a|Let me show|Meet |Introducing', 'English: direct offer hook'),
    (r'No config|No setup|Zero config|One command|Single file', 'English: zero-friction hook'),
    (r'你有没有想过', '直接对读者提问'),
    (r'如果.*会怎样', '假设式钩子'),
    (r'你上次.*的时候', '唤起个人体验'),
    (r'你刚.*就', '代入读者场景'),
    (r'你准备|你要|你需要', '直接对读者说话'),
    (r'你确定', '挑战式钩子'),
    (r'等一下——|但等一下', '转折提醒'),
    (r'不是.*而是', '颠覆预期'),
    (r'别.*先', '阻止-引导结构'),
    (r'我小时候|我小时候常|小时候', '个人叙事钩子'),
    (r'零依赖|零安装|不用装|不需要装|双击即', '降低心理门槛'),
    (r'一条命令|一行命令|三秒|30 秒', '强调易用性'),
    (r'安检门|照妖镜|试金石', '强比喻'),
    (r'没有剧本|没有规则|没有预设|没有裁判', '反常规设定，引发好奇'),
    (r'你见过|你有没有看过', '邀请式钩子'),
    (r'想象一下|假设.*你', '想象力钩子'),
    (r'\d+个|\d+种|\d+条|\d+家|\d+年', '数据冲击，用具体数字建立可信度'),
    (r'有一次|那天.*我|去年|前些天', '故事开场，用个人经历拉近距离'),
    (r'不是吗|难道|岂不', '反问钩子，让读者在心里回答'),
    (r'还在.*吗|别再|不要再', '紧迫感钩子，制造痛点紧迫'),
    (r'与其.*不如|是.*还是', '对比选择，让读者站队'),
    (r'你听说过|你知道.*吗', '你知道式钩子，引发求知欲'),
    (r'从.*到|从一个.*到另一个', '旅程感钩子，暗示成长或变化'),
    (r'这不是.*而是|你以为.*其实', '认知反转钩子'),
    (r'别误会|先说清楚|坦白说', '坦诚开场钩子，降低戒备'),
]

# 第一屏缺失信号
MISSING_SIGNALS = [
    ('what', '第一段是否回答了「这是什么」',
     lambda t, s, p: bool(re.search(r'(是一个|一种|一款|用来|用于|可以把|能将|把.*变成)', p))),
    ('why', '第一段是否说明了「为什么需要这个」',
     lambda t, s, p: bool(re.search(r'(当.*时候|如果你|当你|如果.*需要|问题|痛点|麻烦|混乱)', p))),
    ('reader', '是否直接对读者说话（用「你」/ you）',
     lambda t, s, p: '你' in p or ' you ' in p.lower() or p.lower().startswith('you ')),
    ('concrete', '是否包含具体可感知的成果或动作',
     lambda t, s, p: bool(re.search(r'(打开|双击|运行|看到|得到|生成|创建|对比|猜)', p))),
]


def extract_frontmatter(text):
    '''提取 README 的标题、副标题行、第一段正文'''
    lines = text.split('\n')
    title = ''
    subtitle = ''
    first_para_lines = []

    # 找标题（第一个 # 开头的行）
    in_para = False
    for i, line in enumerate(lines):
        line_stripped = line.strip()
        if line_stripped.startswith('# ') or line_stripped.startswith('# **'):
            title = line_stripped.lstrip('#').lstrip(' *').strip()
            continue
        # 加粗行可能是副标题（**...**）
        if not title:
            continue
        # 空的加粗行 = 副标题
        if line_stripped.startswith('**') and line_stripped.endswith('**') and not in_para:
            subtitle = line_stripped.strip('*').strip()
            continue
        if line_stripped == '' and not in_para:
            continue
        if line_stripped.startswith('## '):
            break
        if line_stripped.startswith('---'):
            break
        # 收集第一段
        if not in_para:
            in_para = True
        if in_para:
            if line_stripped == '':
                if first_para_lines:
                    break
                continue
            # 跳过分隔符和代码块
            if line_stripped.startswith('```'):
                break
            if line_stripped.startswith('|'):
                break
            first_para_lines.append(line_stripped)

    first_para = ' '.join(first_para_lines)

    # 如果副标题（加粗行）存在但正文为空，说明加粗行本身就是第一段钩子
    if not first_para and subtitle:
        first_para = subtitle

    return title, subtitle, first_para


def scan_hooks(title, subtitle, first_para):
    '''检查开头包含哪些钩子信号'''
    combined = f'{title} {subtitle} {first_para[:500]}'
    found = []
    for pattern, desc in HOOK_PATTERNS:
        if re.search(pattern, combined):
            found.append(desc)
    return found


def check_signals(title, subtitle, first_para):
    '''检查第一屏是否覆盖基本信息'''
    results = {}
    for key, desc, check_fn in MISSING_SIGNALS:
        results[key] = {
            'description': desc,
            'present': check_fn(title, subtitle, first_para)
        }
    return results


def score_project(hooks, signals):
    '''综合评分 0–10, 只考虑第一屏吸引力'''
    score = 0
    # 钩子加分（最多 5 分）
    hook_count = len(hooks)
    score += min(hook_count, 5)
    # 信号加分（最多 5 分）
    present_count = sum(1 for s in signals.values() if s['present'])
    score += present_count * 1.25
    return round(min(score, 10), 1)


def grade_label(score):
    if score >= 8:
        return 'A — 打开就想往下看'
    elif score >= 6:
        return 'B — 合格的吸引力'
    elif score >= 4:
        return 'C — 能做事但缺一个钩子'
    elif score >= 2:
        return 'D — 功能描述型，建议加开场钩子'
    else:
        return 'E — 几乎没考虑第一屏'



def suggest_improvements(title, subtitle, first_para, hooks, signals):
    """根据缺失信号生成可操作的具体改进建议"""
    suggestions = []
    if not title or len(title) < 5:
        suggestions.append('标题缺失或太短。好的项目标题应该让人一看就知道它解决什么问题。')
    elif len(title) < 15:
        suggestions.append(f'标题「{title}」偏短，可以考虑补充副标题来交代项目定位。')
    if not subtitle and first_para:
        suggestions.append('缺少副标题。在标题下方用一句话点明「这是什么」或「为什么需要它」，能帮项目使用者在三秒内决定要不要往下看。')
    para_len = len(first_para)
    if para_len < 30:
        suggestions.append('第一段内容很少或没有抓到正文。可能是 README 标题后紧跟 ## 分节，导致解析器未提取到正文。建议在标题和第一个分节之间保留一段引导文字。')
    elif para_len > 300:
        suggestions.append(f'第一段偏长（{para_len} 字），建议精简到 1-2 句话，让项目使用者在快速浏览时一看抓住重点。')
    if not signals.get('what', {}).get('present'):
        suggestions.append('第一段没有明确回答「这是什么」。试着用「这是一个/一款/一种...」开头，让人立刻知道项目类型。')
    if not signals.get('why', {}).get('present'):
        suggestions.append('没有说明「为什么需要它」。可以提一个具体场景或痛点——「当你...的时候」这类句式很有效。')
    if not signals.get('reader', {}).get('present'):
        suggestions.append('没有直接对读者说话。试试用「你」来拉近距离——「你打开这个页面，说明你遇到过...」')
    if not signals.get('concrete', {}).get('present'):
        suggestions.append('缺少具体可感知的成果描述。加入「打开」「双击」「运行」「对比」「看到」这类动作词，让读者能想象自己使用后的结果。')
    if len(hooks) == 0:
        suggestions.append('第一屏完全没有钩子。可以试试：以问句开场、用强比喻（安检门/照妖镜）、或个人叙事（「我小时候...」）。')
    elif len(hooks) == 1:
        suggestions.append(f'当前只有一个钩子（{hooks[0]}），再叠加一个不同类型的钩子效果更好。')
    if not suggestions:
        suggestions.append('第一屏吸引力已经不错，继续保持。')
    return suggestions


def scan_single(path, name):
    readme_path = os.path.join(path, 'README.md')
    if not os.path.isfile(readme_path):
        return None
    with open(readme_path, 'r', encoding='utf-8') as f:
        text = f.read()
    title, subtitle, first_para = extract_frontmatter(text)
    hooks = scan_hooks(title, subtitle, first_para)
    signals = check_signals(title, subtitle, first_para)
    score = score_project(hooks, signals)
    return {
        'suggestions': suggest_improvements(title, subtitle, first_para, hooks, signals),
        'name': name,
        'title': title[:80],
        'subtitle': subtitle[:100],
        'first_para_preview': first_para[:150],
        'hooks': hooks,
        'signals': signals,
        'score': score,
        'grade': grade_label(score),
    }


def main():
    target_project = None
    json_output = False
    for arg in sys.argv[1:]:
        if arg == '--json':
            json_output = True
        elif arg.startswith('-p'):
            idx = sys.argv.index(arg)
            if idx + 1 < len(sys.argv) and not sys.argv[idx+1].startswith('--'):
                target_project = sys.argv[idx+1]

    results = []
    if target_project:
        target_path = os.path.join(PROJECTS_DIR, target_project)
        if os.path.isdir(target_path):
            r = scan_single(target_path, target_project)
            if r:
                results.append(r)
    else:
        for name in sorted(os.listdir(PROJECTS_DIR)):
            path = os.path.join(PROJECTS_DIR, name)
            if os.path.isdir(path) and not name.startswith('.'):
                r = scan_single(path, name)
                if r:
                    results.append(r)

    results.sort(key=lambda x: x['score'])

    if json_output:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return

    print('=== HookScan 第一屏吸引力报告 ===')
    print(f'扫描项目数: {len(results)}\n')
    for r in results:
        print(f"[{r['grade']}]  {r['name']:30s}  得分 {r['score']}")
        if r['hooks']:
            print(f"    钩子: {'; '.join(r['hooks'][:3])}")
        if r.get('suggestions'):
            for s in r['suggestions'][:2]:
                print(f"    -> {s}")
        print()

    print('---')
    print('评分标准：0–10 分，只看第一屏吸引力（标题 + 副标题 + 第一段）')
    print('A: 打开就想往下看 | B: 合格 | C: 有功能缺钩子 | D: 纯功能描述 | E: 几乎没考虑第一屏')


if __name__ == '__main__':
    main()
