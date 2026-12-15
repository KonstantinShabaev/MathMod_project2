"""Paired sensitivity and descriptive Spearman correlations; no inference on demand."""
from statistics import mean,correlation
from collections import defaultdict
from passenger_access import name_limits


def inventory(feed,districts,audits,raw,filtered):
    from task4_stops import location,DATES
    old={s for e in raw.values() for s,v in e}; new={s for e in filtered.values() for s,v in e}
    fields=('raw_events','allowed_events','excluded_events','name_pickup','name_dropoff','field_pickup','field_dropoff','nonplatform')
    rows=[]
    for s in sorted(districts):
        st=feed.stops[s]; p,d=name_limits(st.get('stop_name','')); counts={k:sum(audits[day].get(s,{}).get(k,0) for day in DATES) for k in fields}
        assert counts['raw_events']==counts['allowed_events']+counts['excluded_events']
        status='passenger_corridors' if s in new else 'excluded_access' if s in old else 'no_observed_outgoing'
        rows.append(dict(**location(feed,districts,s),location_type=st.get('location_type') or '0',name_pickup_forbidden=p,name_dropoff_forbidden=d,status=status,**counts))
    return rows


def sensitivity(before,after):
    from task4_stops import PERIODS,QUOTAS
    idx={(r['date'],r['window'],r['stop_id']):r for r in before}
    result=[]
    for day,w,_,_ in PERIODS:
        for district in (*QUOTAS,'Все три района'):
            group=[r for r in after if r['date']==day and r['window']==w and (district=='Все три района' or r['district']==district)]
            pairs=[(idx[day,w,r['stop_id']],r) for r in group]
            old=[x['probability_over_10'] for x,y in pairs if x['corridor_count']]; new=[y['probability_over_10'] for x,y in pairs if y['corridor_count']]
            common=[(x,y) for x,y in pairs if x['corridor_count'] and y['corridor_count']]
            result.append(dict(date=day,window=w,district=district,old_n=len(old),new_n=len(new),common_n=len(common),old_risk_mean=mean(old) if old else None,new_risk_mean=mean(new) if new else None,delta_pp=100*(mean(new)-mean(old)) if old and new else None,common_old_risk=mean(x['probability_over_10'] for x,y in common) if common else None,common_new_risk=mean(y['probability_over_10'] for x,y in common) if common else None,common_delta_pp=100*mean(y['probability_over_10']-x['probability_over_10'] for x,y in common) if common else None,old_departures=sum(x['departures'] for x,y in pairs),new_departures=sum(y['departures'] for x,y in pairs)))
    return result


def ranks(values):
    order=sorted(range(len(values)),key=values.__getitem__); out=[0.0]*len(values); i=0
    while i<len(order):
        j=i+1
        while j<len(order) and values[order[j]]==values[order[i]]: j+=1
        for k in order[i:j]: out[k]=(i+1+j)/2
        i=j
    return out


def spearman(x,y):
    if len(x)<2 or len(set(x))<2 or len(set(y))<2: return None
    return max(-1,min(1,correlation(ranks(x),ranks(y))))


def correlations(platforms):
    from task4_stops import PERIODS,QUOTAS
    result=[]
    for day,w,_,_ in PERIODS:
        for district in (*QUOTAS,'Все три района'):
            group=[r for r in platforms if r['date']==day and r['window']==w and r['corridor_count'] and (district=='Все три района' or r['district']==district)]
            for metric in ('probability_over_10','mean_wait_min'):
                g=[r for r in group if r[metric] is not None]
                result.append(dict(date=day,window=w,district=district,metric=metric,n=len(g),excluded_nonfinite=len(group)-len(g),spearman_rho=spearman([r['departures'] for r in g],[r[metric] for r in g])))
    return result


def plot_diagnostics(platforms,sens,path):
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from task4_stops import PERIODS
    fig,ax=plt.subplots(1,2,figsize=(12,5),layout='constrained')
    for day,w,_,_ in PERIODS:
        g=[r for r in platforms if r['date']==day and r['window']==w and r['corridor_count']]
        ax[0].scatter([r['departures'] for r in g],[100*r['probability_over_10'] for r in g],s=7,alpha=.27,label=f'{day[5:]} {w}')
    ax[0].set(xlabel='Отправлений за окно',ylabel='Риск >10 мин, %',title='Частота и риск по платформам'); ax[0].legend(fontsize=7)
    g=[r for r in sens if r['district']=='Все три района']; x=list(range(len(g)))
    ax[1].bar([i-.18 for i in x],[r['old_risk_mean']*100 for r in g],.35,label='Без фильтра')
    ax[1].bar([i+.18 for i in x],[r['new_risk_mean']*100 for r in g],.35,label='С фильтром')
    ax[1].set_xticks(x,[f"{r['date'][5:]}\n{r['window']}" for r in g],fontsize=8); ax[1].set(ylabel='Средний риск, %',title='Чувствительность к фильтрации'); ax[1].legend()
    for a in ax: a.grid(axis='y',alpha=.2)
    fig.savefig(path,dpi=160); plt.close(fig)


def report_extra(inv,sens,corr,stats):
    from task4_stops import pct,fmt
    lines=['','## Доступность для пассажиров и чувствительность','','Источник кодов: [GTFS Schedule Reference](https://gtfs.org/documentation/schedule/reference/#stop_timestxt). Для обычной посадки/высадки допустимы только 0 или пустое значение; 1 запрещает операцию, 2/3 требуют согласования; неизвестный код консервативно исключаем. Проверка на уровне (trip_id, stop_sequence, stop_id), а не всего маршрута. Дополнительно учитываем явные ограничения в названиях и location_type. Не перескакиваем через служебные точки: исследуем строго непосредственный следующий stop_id, поэтому возможные поездки дальше него не оцениваются. При конфликте запрет имеет приоритет. Отсутствие поля означает штатное значение по GTFS, но не подтверждает реальную доступность.', '', f"Поля pickup_type/drop_off_type присутствуют: {stats['pickup_type_present']}/{stats['drop_off_type_present']}; прочитано строк stop_times: {stats['raw_rows']}. Исключено событий по двум суткам: {sum(r['excluded_events'] for r in inv)} (причины могут пересекаться). Платформ без допустимого исходящего перегона после фильтрации, но с исходным: {sum(r['status']=='excluded_access' for r in inv)}. Все географические ID сохранены.", '', '[Инвентаризация](../results/task4_access_inventory.csv); [сводка кодов GTFS](../results/task4_access_fields.csv); [чувствительность](../results/task4_sensitivity.csv); [корреляции](../results/task4_correlations.csv).', '', '| Дата | Окно | Риск до | Риск после | Δ, п.п. | Δ общих платформ, п.п. |','|---|---|---:|---:|---:|---:|']
    for r in sens:
        if r['district']=='Все три района': lines.append(f"| {r['date']} | {r['window']} | {pct(r['old_risk_mean'])} | {pct(r['new_risk_mean'])} | {fmt(r['delta_pp'])} | {fmt(r['common_delta_pp'])} |")
    lines+=['','Первая разность учитывает изменение состава платформ; вторая — только общие платформы, но набор допустимых целей внутри них также может измениться. Это сравнение двух политик, а не эффект изменения реального расписания.','', 'Корреляция Спирмена между числом отправлений и показателями рассчитывается отдельно для каждой даты, окна и района; для E — только конечные оценки, число исключённых сохранено. Ранговая связь описательная, не причинная; при постоянном ряде коэффициент не определён.','', '| Дата | Окно | Показатель | n | ρ |','|---|---|---|---:|---:|']
    for r in corr:
        if r['district']=='Все три района': lines.append(f"| {r['date']} | {r['window']} | {r['metric']} | {r['n']} | {fmt(r['spearman_rho'])} |")
    lines+=['','![Чувствительность и частота](../results/task4_diagnostics.png)','','Фиксированная совокупность направлений строится отдельно для каждой политики за обе даты. Если допустимое направление существует хотя бы в одну дату, отсутствие будущего отправления в другую дату учитывается как риск 100%.','']
    return '\n'.join(lines)
