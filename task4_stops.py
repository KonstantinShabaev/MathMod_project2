"""Task 4: exhaustive district platforms and directed corridors, plus illustrative sample."""
import argparse, csv, math
from collections import defaultdict, Counter
from pathlib import Path
from statistics import mean, median
from clean import CleanFeed
from network_graphs import district_stops, distance_m
from stop_metrics import corridor_events, describe, wait_metrics
from test_task4 import CASES
from passenger_access import read_access, event_sets
from task4_diagnostics import inventory, sensitivity, correlations, plot_diagnostics, report_extra

DATES=('2026-12-08','2026-12-13')
WINDOWS=(('07:00–09:00',25200,32400),('12:00–14:00',43200,50400))
QUOTAS={'Адмиралтейский':3,'Центральный':3,'Колпинский':2}
SHA='2ba6bda5040b4e686b59e3fe4b146e64a5702cbcdafc14640233ec34538e554f'
PERIODS=[(d,w,a,b) for d in DATES for w,a,b in WINDOWS]

def write_csv(path,rows):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    if not rows: raise ValueError(f'No rows for {path}')
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def read_csv(path):
    with open(path,encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))

def verify_feed(path):
    from fetch_feed import sha256
    if sha256(Path(path))!=SHA: raise ValueError('Incorrect team feed SHA-256; do not use latest')

def synthetic_rows():
    rows=[]
    for name,ts,a,b,expected,risk,cov in CASES:
        m=wait_metrics([t*60 for t in ts],a*60,b*60)
        ok=(m.mean_wait_min is None if expected is None else m.mean_wait_min is not None and math.isclose(expected,m.mean_wait_min)) and math.isclose(risk,m.probability_over_10) and math.isclose(cov,m.coverage)
        assert ok,name
        rows.append(dict(case=name,departures_min=';'.join(map(str,ts)),window_start_min=a,window_end_min=b,expected_mean_min=expected,actual_mean_min=m.mean_wait_min,expected_risk=risk,actual_risk=m.probability_over_10,expected_coverage=cov,actual_coverage=m.coverage,passed=ok))
    return rows

def district_label(name):
    for key in QUOTAS:
        if key.casefold() in name.casefold(): return key
    return name

def location(feed,districts,s):
    st=feed.stops[s]
    return dict(district=district_label(districts[s]),stop_id=s,stop_name=st['stop_name'],lat=float(st['stop_lat']),lon=float(st['stop_lon']))

def all_results(feed,events,districts):
    """Fixed union of outgoing corridors over both dates, including those absent on one day.
    Every geographically assigned stop_id is recorded, including no outgoing corridor.
    For a platform, choose a corridor uniformly, then an arrival uniformly in the window.
    """
    universe=sorted(set().union(*(set(e) for e in events.values())))
    assert all(s in districts for s,v in universe)
    by_stop=defaultdict(list)
    for s,v in universe: by_stop[s].append(v)
    rows=[]; platforms=[]; comparisons=[]
    for s in sorted(districts):
        base=location(feed,districts,s); targets=by_stop[s]
        for day,w,a,b in PERIODS:
            block=[]; routes=set()
            for v in targets:
                es=events[day].get((s,v),[])
                m=describe(es,a,b)
                row=dict(date=day,window=w,**base,next_stop_id=v,next_stop_name=feed.stops[v]['stop_name'],**m,active_day=bool(es))
                rows.append(row); block.append(row)
                group=defaultdict(list)
                for t,r in es: group[r].append((t,r))
                inside={r for t,r in es if a<=t<b}; routes.update(inside)
                for route in sorted(inside):
                    single=describe(group[route],a,b)
                    assert m['probability_over_10']<=single['probability_over_10']+1e-10
                    if single['mean_wait_min'] is not None:
                        assert m['mean_wait_min'] is not None and m['mean_wait_min']<=single['mean_wait_min']+1e-10
                    comparisons.append(dict(date=day,window=w,**base,next_stop_id=v,next_stop_name=row['next_stop_name'],route_id=route,route_name=feed.route_name(route),single_mean_min=single['mean_wait_min'],pooled_mean_min=m['mean_wait_min'],single_risk=single['probability_over_10'],pooled_risk=m['probability_over_10']))
            n=len(block); finite=[r['mean_wait_min'] for r in block if r['mean_wait_min'] is not None]
            platforms.append(dict(date=day,window=w,**base,location_type=feed.stops[s].get('location_type') or '0',corridor_count=n,active_day_corridors=sum(r['active_day'] for r in block),active_window_corridors=sum(r['departures']>0 for r in block),departures=sum(r['departures'] for r in block),route_count=len(routes),mean_wait_min=mean(finite) if n and len(finite)==n else None,probability_over_10=mean(r['probability_over_10'] for r in block) if n else None,coverage=mean(r['coverage'] for r in block) if n else None,status=('no_outgoing_corridor_both_days' if not n else 'no_departures_in_window' if not any(r['departures'] for r in block) else 'has_departures')))
    assert len(rows)==len(universe)*len(PERIODS)
    assert len(platforms)==len(districts)*len(PERIODS)
    assert len({(r['date'],r['window'],r['stop_id'],r['next_stop_id']) for r in rows})==len(rows)
    assert len({(r['date'],r['window'],r['stop_id']) for r in platforms})==len(platforms)
    return rows,platforms,comparisons

def quantile(values,q):
    if not values: return None
    a=sorted(values); i=q*(len(a)-1); l=int(i); return a[l]+(i-l)*(a[min(l+1,len(a)-1)]-a[l])

def summarize(platforms):
    """Equal weight per platform with observed outgoing corridors. Report finite subset explicitly."""
    result=[]
    for day,w,_,_ in PERIODS:
        batch=[r for r in platforms if r['date']==day and r['window']==w]
        for district in (*QUOTAS,'Все три района'):
            group=[r for r in batch if district=='Все три района' or r['district']==district]
            valid=[r for r in group if r['corridor_count']]; risks=[r['probability_over_10'] for r in valid]; waits=[r['mean_wait_min'] for r in valid if r['mean_wait_min'] is not None]
            result.append(dict(date=day,window=w,district=district,platforms_total=len(group),platforms_with_corridors=len(valid),platforms_no_corridors=len(group)-len(valid),platforms_no_departures=sum(r['departures']==0 for r in valid),corridors_total=sum(r['corridor_count'] for r in valid),departures_total=sum(r['departures'] for r in valid),risk_mean=mean(risks) if risks else None,risk_median=median(risks) if risks else None,risk_p90=quantile(risks,.9),risk_zero_count=sum(x==0 for x in risks),risk_over_30_count=sum(x>.3 for x in risks),finite_wait_platforms=len(waits),unbounded_wait_platforms=len(valid)-len(waits),wait_mean_finite=mean(waits) if waits else None,wait_median_finite=median(waits) if waits else None,wait_p90_finite=quantile(waits,.9)))
    return result

def select_examples(rows, min_distance=100):
    """Illustration, not an estimator. 3/3/2 platforms; low/middle/high service.
    Prefer shared corridors with >=2 distinct routes across windows and positive
    departures in all four. Fallback to other observed corridors if needed.
    Representative corridor chosen by volume (not outcome); no nearby duplicates.
    """
    groups=defaultdict(list)
    for r in rows: groups[r['stop_id'],r['next_stop_id']].append(r)
    candidates=defaultdict(list); by_platform=defaultdict(list)
    for (s,v),b in groups.items():
        r=b[0]; n=sum(x['departures'] for x in b); route_ids=set().union(*(set(x['route_ids'].split(';'))-{''} for x in b))
        if n==0: continue
        tier=0 if len(route_ids)>=2 and all(x['departures']>0 for x in b) else 1
        by_platform[s].append((tier,-n,v,b))
    for s,opts in by_platform.items():
        tier,neg,v,b=min(opts,key=lambda x:x[:3]); r=b[0]
        candidates[r['district']].append(dict(stop_id=s,next_stop_id=v,lat=r['lat'],lon=r['lon'],volume=-neg,tier=tier))
    selected=[]
    for district,quota in QUOTAS.items():
        pool=sorted(candidates[district],key=lambda x:(x['volume'],x['stop_id'],x['next_stop_id']))
        if len(pool)<quota: raise RuntimeError(f'Not enough illustration candidates: {district}')
        preferred=[r for r in pool if r['tier']==0]
        ranks=[0,.5,1] if quota==3 else [0,1]
        for q in ranks:
            def eligible(r):
                return all(r['stop_id']!=s['stop_id'] and distance_m((r['lat'],r['lon']),(s['lat'],s['lon']))>=min_distance for s in selected)
            # Try preferred pool first; rank against its own volume distribution.
            choice=None
            for options in (preferred,pool):
                if not options: continue
                target=quantile([r['volume'] for r in options],q)
                available=[r for r in options if eligible(r)]
                if available:
                    choice=min(available,key=lambda r:(abs(r['volume']-target),r['tier'],r['stop_id'],r['next_stop_id'])); break
            if choice is None: raise RuntimeError(f'Cannot select geographically distinct examples in {district}; review 100m rule')
            selected.append(dict(**choice,district=district,illustration_rank=q))
    return selected

def plot_examples(rows,path):
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    labels=list(dict.fromkeys((r['stop_id'],r['stop_name']) for r in rows)); x=list(range(len(labels)))
    fig,axes=plt.subplots(2,1,figsize=(14,9),sharex=True,layout='constrained')
    for i,(day,w,_,_) in enumerate(PERIODS):
        batch={r['stop_id']:r for r in rows if r['date']==day and r['window']==w}; pos=[v+(i-1.5)*.19 for v in x]
        for ax,key,mult in [(axes[0],'mean_wait_min',1),(axes[1],'probability_over_10',100)]:
            vals=[float('nan') if batch[s][key] is None else batch[s][key]*mult for s,n in labels]
            bars=ax.bar(pos,vals,width=.18,label=f'{day[5:]} {w}')
            if key=='mean_wait_min':
                for p,v in zip(pos,vals):
                    if math.isnan(v): ax.annotate('∞',(p,0),fontsize=8,ha='center',va='bottom')
            else:
                for bar,v in zip(bars,vals):
                    if v>0: ax.annotate(f'{v:.1f}',(bar.get_x()+bar.get_width()/2,v),fontsize=6,ha='center',va='bottom',rotation=90)
    axes[0].set_ylabel('Среднее ожидание, мин'); axes[1].set_ylabel('P(ожидание > 10 мин), %')
    maxrisk=max(r['probability_over_10']*100 for r in rows); axes[1].set_ylim(0,max(1,maxrisk*1.25))
    axes[1].set_xticks(x,[f'{n[:35]}\n[{s}]' for s,n in labels],rotation=25,ha='right',fontsize=8)
    for ax in axes: ax.grid(axis='y',alpha=.25); ax.legend(fontsize=8,ncol=2)
    fig.suptitle('Иллюстративные перегоны 8 платформ (∞ — нет будущего рейса для части окна)'); fig.savefig(path,dpi=160); plt.close(fig)

def plot_overall(platforms,summary,path):
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(2,2,figsize=(13,9),layout='constrained'); colors=['#4477aa','#66ccee','#228833','#cc6677']
    for (day,w,_,_),c in zip(PERIODS,colors):
        batch=[r for r in platforms if r['date']==day and r['window']==w and r['corridor_count']]
        for ax,key,mult in [(axes[0,0],'probability_over_10',100),(axes[0,1],'mean_wait_min',1)]:
            v=sorted(r[key]*mult for r in batch if r[key] is not None)
            if v: ax.step(v,[(i+1)/len(v) for i in range(len(v))],where='post',label=f'{day[5:]} {w} (n={len(v)})',color=c)
    axes[0,0].set(xlabel='Риск >10 мин, %',ylabel='Доля платформ ≤ x',xlim=(0,100),title='Распределение риска: все оцениваемые платформы')
    axes[0,1].set(xlabel='Среднее ожидание, мин (только конечные)',ylabel='Доля конечных оценок ≤ x',title='Распределение ожидания (без ∞)')
    for ax in axes[0]: ax.legend(fontsize=7); ax.grid(alpha=.2)
    x=list(range(4)); labels=[*QUOTAS,'Все три района']
    for i,((day,w,_,_),c) in enumerate(zip(PERIODS,colors)):
        by={r['district']:r for r in summary if r['date']==day and r['window']==w}; pos=[v+(i-1.5)*.19 for v in x]
        axes[1,0].bar(pos,[100*by[d]['risk_mean'] if by[d]['risk_mean'] is not None else float('nan') for d in labels],width=.18,color=c,label=f'{day[5:]} {w}')
        axes[1,1].bar(pos,[100*by[d]['unbounded_wait_platforms']/by[d]['platforms_with_corridors'] if by[d]['platforms_with_corridors'] else float('nan') for d in labels],width=.18,color=c,label=f'{day[5:]} {w}')
    axes[1,0].set_ylabel('Средний риск, %'); axes[1,1].set_ylabel('Платформы с бесконечным E, %')
    for ax in axes[1]: ax.set_xticks(x,labels,rotation=15,ha='right'); ax.set_ylim(0,100); ax.grid(axis='y',alpha=.2); ax.legend(fontsize=7)
    max_inf=max((100*r['unbounded_wait_platforms']/r['platforms_with_corridors'] for r in summary if r['platforms_with_corridors']),default=0)
    axes[1,1].set_ylim(0,max(1,max_inf*1.25))
    for container in axes[1,1].containers:
        axes[1,1].bar_label(container,fmt='%.1f',fontsize=6,padding=2)
    fig.suptitle('Все остановки трёх районов: распределения и территориальное сравнение'); fig.savefig(path,dpi=160); plt.close(fig)

def fmt(v): return 'н/д' if v is None else f'{v:.2f}'
def pct(v): return 'н/д' if v is None else f'{100*v:.2f}%'
def report(rows,platforms,summary,comparisons,selected,examples):
    n=len({r['stop_id'] for r in platforms}); u=len({r['stop_id'] for r in platforms if r['corridor_count']}); k=len({(r['stop_id'],r['next_stop_id']) for r in rows})
    lines=['# Задание 4. Показатели остановок','', '## Методика','',
    f'Использованы CleanFeed, фиксированный фид 06.12.2026 (SHA-256 `{SHA}`), даты 08 и 13 декабря, окна 07:00–09:00 и 12:00–14:00. Все {n} stop_id внутри сохранённых полигонов трёх районов включены в инвентаризацию; у {u} обнаружен допустимый пассажирский исходящий перегон хотя бы в одну дату, у {n-u} — нет. Последние остановки рейсов не образуют исходящих перегонов. Границы, очистка и координаты совпадают с заданиями 1–2. Следующая остановка может находиться вне района.', '',
    f'По всем {k} ориентированным перегонам (объединение за две даты) вычисляем E_stop и P_stop; число комбинаций {len(rows)}. Совместимы только рейсы с одной платформы на одну непосредственную следующую остановку. Для платформы с несколькими направлениями дополнительно усредняем оценки по фиксированному набору её перегонов с равным весом. Это условная модель: сначала равновероятно выбирается соседняя цель, затем равномерный момент прихода. При отсутствии будущего рейса риск равен 1, E бесконечно (в CSV пустое); если хотя бы один перегон имеет бесконечное E, агрегированное E платформы бесконечно. Если допустимых перегонов нет в обе даты, показатели не определены, а не 0 и не 100%. Риск района — среднее по оцениваемым платформам (каждая с равным весом); статистики E рассчитаны только по конечным значениям, число исключённых явно указано. Отсутствие рейса внутри окна не тождественно отсутствию будущего рейса.', '',
    '## Карточки и проверка','', 'См. [карточки](cards/task4_metrics.md), [9 искусственных сценариев](../results/task4_synthetic.csv) и `test_task4.py`. Регулярное расписание имеет E=5 мин, риск 0%; пары E=9,05 мин, риск 45%; длинный провал E=9,17 мин, риск 33,33%. Это показывает, что метрики не дублируют друг друга.', '', '## Полный охват и сводка','', '| Дата | Окно | Район | Всего ID | Оцениваемых | Без перегонов | Риск, среднее | Медиана E конечных, мин | E = ∞ |','|---|---|---|---:|---:|---:|---:|---:|---:|']
    for r in summary: lines.append(f"| {r['date']} | {r['window']} | {r['district']} | {r['platforms_total']} | {r['platforms_with_corridors']} | {r['platforms_no_corridors']} | {pct(r['risk_mean'])} | {fmt(r['wait_median_finite'])} | {r['unbounded_wait_platforms']} |")
    lines+=['','![Полные распределения](../results/task4_all_districts.png)','','[Все платформы × 4 окна](../results/task4_all_platforms.csv); [все перегоны × 4 окна](../results/task4_all_corridors.csv); [сводка](../results/task4_district_summary.csv); [сравнение с отдельными маршрутами](../results/task4_route_comparison.csv).','','## Иллюстративная выборка','', 'Восемь платформ (3/3/2) показаны отдельно для читаемости, а не для оценки районов. Для каждой выбирается перегон с наибольшим объёмом среди предпочтительных (не менее двух route_id суммарно и есть отправления во всех окнах); при отсутствии — среди остальных с отправлениями в исследуемых окнах. Выбираем платформы с низкой, средней и высокой интенсивностью среди кандидатов (в Колпинском — низкой и высокой). Минимальная дистанция между выбранными платформами 100 м; выбор не использует E или P. Это иллюстрация, а не случайная выборка.', '', '| Район | Платформа | Следующая остановка | Отправлений за 4 окна |','|---|---|---|---:|']
    for s in selected:
        r=next(r for r in examples if r['stop_id']==s['stop_id']); lines.append(f"| {s['district']} | {r['stop_name']} [{s['stop_id']}] | {r['next_stop_name']} [{s['next_stop_id']}] | {s['volume']} |")
    lines+=['','![Восемь иллюстративных платформ](../results/task4_stops.png)','','[32 строки иллюстративной выборки](../results/task4_stops.csv).','','## Интерпретация','']
    for w,_,_ in WINDOWS:
        a,b=[next(r for r in summary if r['district']=='Все три района' and r['window']==w and r['date']==d) for d in DATES]
        if a['risk_mean'] is not None and b['risk_mean'] is not None:
            change=(b['risk_mean']-a['risk_mean'])*100; delta=(b['departures_total']/a['departures_total']-1)*100 if a['departures_total'] else None
            lines.append(f"- {w}: риск в будни {pct(a['risk_mean'])}, в выходной {pct(b['risk_mean'])} ({change:+.2f} п.п.); отправлений {a['departures_total']} → {b['departures_total']}"+(f" ({delta:+.1f}%)." if delta is not None else '.'))
    valid=[r for r in platforms if r['probability_over_10'] is not None]; finite=[r for r in valid if r['mean_wait_min'] is not None]
    if valid:
        lines.append(f'- Нулевой риск: {sum(r["probability_over_10"]==0 for r in valid)} из {len(valid)} оценок платформ; риск >30%: {sum(r["probability_over_10"]>.3 for r in valid)}. Бесконечное среднее: {len(valid)-len(finite)} из {len(valid)}. Неопределённые из-за отсутствия перегонов отдельно: {len(platforms)-len(valid)}.')
    if finite: lines.append(f'- Диапазон конечных E по платформам: {min(r["mean_wait_min"] for r in finite):.2f}–{max(r["mean_wait_min"] for r in finite):.2f} мин. Длинные ожидания могут включать рейсы далеко за пределами окна.')
    gains=[r for r in comparisons if r['single_risk']-r['pooled_risk']>1e-10]
    lines.append(f'- На одинаковых перегонах объединение не ухудшает риск ни в одном из {len(comparisons)} сравнений; строгое улучшение в {len(gains)}. Это математическое следствие расширения множества допустимых рейсов, а не свидетельство фактической синхронизации.')
    if gains:
        g=max(gains,key=lambda r:r['single_risk']-r['pooled_risk']); lines.append(f"- Пример максимального снижения риска: {g['stop_name']} [{g['stop_id']}] → {g['next_stop_name']} [{g['next_stop_id']}], маршрут {g['route_name']} (route_id {g['route_id']}), {g['date']} {g['window']}: {pct(g['single_risk'])} → {pct(g['pooled_risk'])}.")
    lines+=['','Ограничения: плановое расписание, нет данных о спросе, опозданиях, вместимости; ограничения посадки/высадки учитываются по GTFS и явным пометкам названий, но фактическую доступность проверить нельзя. Не объединяем разные stop_id; близкие платформы остаются в полном исследовании как отдельные записи. Совместимость локальная; равные веса целей и платформ — допущения, не пассажиропоток. Множество перегонов фиксировано только для двух исследованных суток, поэтому выводы не распространяются на другие даты и весь город.','']
    return '\n'.join(lines)

CARDS='''# Карточки показателей задания 4

Общие определения: одна платформа s и одна непосредственная следующая остановка v; объединение отправлений всех route_id, следующих по s→v. T = b−a, U равномерно на [a,b); W(U) = min{t−U: t≥U, t — подходящее отправление}; если следующего рейса в сутках обслуживания нет, W=∞. Время в секундах, без обрезания после 24:00. Для интегрирования используем уникальные моменты отправления; число рейсов отдельно сохраняет совпадения.

## Среднее ожидание E_stop

| Поле | Что указать |
|---|---|
| Название и вопрос | E_stop: сколько в среднем ждать любой подходящий транспорт на платформе? |
| Определение | E = (1/(60T)) ∫[a,b] W(u) du, минуты. Для каждого участка [l,r] со следующим рейсом t вклад (r−l)(2t−l−r)/2; рейс после b учитывается. |
| Единицы и направление | Минуты, меньше лучше. |
| Граничные случаи | Пустое расписание или непокрытая часть окна: н/д (математически ∞); единственный рейс — интеграл до него; совпадения не меняют ожидание; время >24:00 сохраняется. |
| Проверка | Регулярное 5; парами 9,05; провал 9,1667 мин; совпадения 10. Фактические значения — task4_synthetic.csv. |
| Что поощряет | Равномерное распределение совместных рейсов, добавление полезных отправлений не ухудшает ожидание. Можно улучшить показатель на выбранном перегоне, ухудшив обслуживание другой цели. |
| Какие ограничения | Равномерное прибытие, нет вместимости и фактических задержек; совместимость только до следующей остановки; пропущенное среднее не равно нулю. |

## Риск длительного ожидания P_stop

| Поле | Что указать |
|---|---|
| Название и вопрос | P_stop: какова вероятность ждать подходящий транспорт больше 10 минут? |
| Определение | P = (1/T) ∫[a,b] 1{W(u)>600} du; вклад участка [l,r] со следующим рейсом t: max(0,min(r,t−600)−l); непокрытая часть целиком входит в числитель. |
| Единицы и направление | Доля 0–1 (или проценты), меньше лучше. |
| Граничные случаи | Пустое расписание: 1; один рейс: зависит от окна; совпадения не меняют риск; после полуночи используется то же время суток обслуживания. |
| Проверка | Регулярное 0; парами 0,45; провал 1/3; совпадения 0,5; пустое 1. |
| Что поощряет | Устранение длинных провалов, в том числе в хвосте окна. Может не различать два расписания с одинаковым риском и разной длительностью ожидания. |
| Какие ограничения | Порог 10 мин — допущение, нет весов пассажиропотока; локальная совместимость. Улучшение этого показателя не гарантирует улучшения среднего или пересадок при перераспределении рейсов. |

Дополнительно сохраняются coverage (доля окна, имеющая последующий рейс), число отправлений, число уникальных моментов и число разных route_id. Это диагностические величины, а не дополнительные заявленные показатели.
'''

CARDS += """
## Агрегирование на уровне платформы и района

Если V(s) — фиксированное множество следующих остановок платформы (объединение за две даты), E(s)=sum(E(s,v))/|V(s)|, P(s)=sum(P(s,v))/|V(s)|. Модель: цель выбирается равновероятно, независимо от момента прихода. Если любой E(s,v) бесконечен, E(s) бесконечен; при пустом V(s) обе оценки не определены. Например, два перегона с E=5 и 10 мин, P=0 и 0,5 дают E(s)=7,5 мин, P(s)=0,25. При отсутствующем втором перегоне E(s)=∞, P(s)=0,5. Проверяется в тестах. Меньше лучше; не отражает реальное распределение целей. Риск района усредняется по платформам с непустым V(s), а статистики конечного E приводятся с отдельным числом бесконечных значений.
"""

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('feed',nargs='?',default='data/ru-spb-feed.zip'); a=p.parse_args(); verify_feed(a.feed)
    write_csv('results/task4_synthetic.csv',synthetic_rows()); f=CleanFeed(a.feed); districts=district_stops(f,'data/team1_districts.geojson'); print('District stop IDs:',len(districts),flush=True)
    assert set(map(district_label,districts.values()))==set(QUOTAS)
    access=read_access(f); events={}; raw={}; audits={}
    for d in DATES:
        raw[d],events[d],audits[d]=event_sets(f,f.parse_date(d),access,set(districts)); print(d,'raw/allowed corridors',len(raw[d]),len(events[d]),flush=True)
    rows,platforms,comparison=all_results(f,events,districts); summary=summarize(platforms); selected=select_examples(rows)
    inv=inventory(f,districts,audits,raw,events); inv_by={r['stop_id']:r for r in inv}
    for r in platforms:
        r['access_status']=inv_by[r['stop_id']]['status']
        if r['access_status']=='excluded_access': r['status']='excluded_access'
    _,old_platforms,_=all_results(f,raw,districts)
    sens=sensitivity(old_platforms,platforms); corr=correlations(platforms)
    write_csv('results/task4_access_inventory.csv',inv)
    excluded=[r for r in inv if r['status']=='excluded_access' or r['name_pickup_forbidden'] or r['excluded_events']]
    with open('results/task4_access_exclusions.csv','w',encoding='utf-8-sig',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=list(inv[0])); writer.writeheader(); writer.writerows(excluded)
    write_csv('results/task4_access_fields.csv',[dict(field=k,count=v) for k,v in sorted(access[2].items())])
    write_csv('results/task4_sensitivity.csv',sens); write_csv('results/task4_correlations.csv',corr)
    plot_diagnostics(platforms,sens,'results/task4_diagnostics.png')
    index={(r['stop_id'],r['next_stop_id'],r['date'],r['window']):r for r in rows}
    examples=[index[s['stop_id'],s['next_stop_id'],d,w] for s in selected for d,w,_,_ in PERIODS]
    assert len(examples)==32 and len({r['stop_id'] for r in examples})==8
    for name,items in [('task4_all_corridors',rows),('task4_all_platforms',platforms),('task4_district_summary',summary),('task4_route_comparison',comparison),('task4_stops',examples),('task4_example_selection',selected)]: write_csv('results/'+name+'.csv',items)
    plot_examples(examples,'results/task4_stops.png'); plot_overall(platforms,summary,'results/task4_all_districts.png')
    Path('report/cards').mkdir(parents=True,exist_ok=True); Path('report/cards/task4_metrics.md').write_text(CARDS+'\nДопуск: штатная посадка на s и высадка на v (GTFS 0/пусто, без явного запрета в названии); другие коды не включены в модель случайного пассажира. См. раздел доступности в отчёте.\n',encoding='utf-8'); Path('report/task4.md').write_text(report(rows,platforms,summary,comparison,selected,examples)+report_extra(inv,sens,corr,access[2]),encoding='utf-8')
    print(f'Task 4: {len(districts)} district IDs, {len(platforms)} platform-period rows, {len(rows)} corridor-period rows, {len(comparison)} comparisons; 8 illustrations')
if __name__=='__main__': main()
