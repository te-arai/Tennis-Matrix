"""TennisMatrix 0.6.4: dashboard refinements and player identification banner."""
import csv
import html
import json
import uuid
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import altair as alt
import plotly.graph_objects as go
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Tennis Skills Tracker and Development", page_icon="🎾", layout="wide")
st.markdown("""<style>
.block-container{max-width:1100px;padding-top:1.6rem}
.hero{background:linear-gradient(110deg,#143e34,#28715d);padding:1.8rem;border-radius:16px;color:white;margin-bottom:1rem}
.hero h1{color:white;margin:0}.hero p{color:#e5f5ec;margin:.5rem 0 0}
div[data-testid='stForm'] div[data-testid='stVerticalBlock']{gap:.4rem}
div[data-testid='stForm'] hr{margin:.25rem 0;border-color:#d7e2dc}
.tm-table-wrap{width:100%;overflow-x:auto;margin:.65rem 0 1.25rem}
.tm-table-wrap.scrollable{max-height:390px;overflow:auto;border:1px solid #dbe8ef;border-radius:8px}
.tm-table-wrap.scrollable thead th{position:sticky;top:0;z-index:1}
.tm-table{width:100%;border-collapse:collapse;font-size:.93rem}
.tm-table th{background:#cde9f9;color:#163b55;font-weight:700;text-align:left;padding:.65rem .75rem;border-bottom:2px solid #8bbbd5;white-space:nowrap}
.tm-table td{padding:.55rem .75rem;border-bottom:1px solid #dbe8ef;vertical-align:top}
.tm-table tbody tr:nth-child(even){background:#f0f8fd}
.tm-table .num{text-align:right;font-variant-numeric:tabular-nums}
.tm-table .total{font-weight:700;background:#e0f0fb}
.tm-table td.gap-positive{color:#18743c;font-weight:700}
.tm-table td.gap-negative{color:#c62828;font-weight:700}
.st-key-dashboard-metrics [data-testid="stMetricValue"]{font-weight:800}
.tm-player-banner{background:#d8eefb;border:1px solid #a4d0e8;border-radius:9px;color:#174765;padding:.8rem 1rem;margin:.35rem 0 1.1rem;font-size:1rem}
</style>""",unsafe_allow_html=True)

@st.cache_data
def load_competencies():
    with (Path(__file__).resolve().parent/'competencies.csv').open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def cloud_config():
    try:
        return (str(st.secrets['SUPABASE_URL']).rstrip('/'),str(st.secrets['SUPABASE_SECRET_KEY']),str(st.secrets['PLAYER_ID']))
    except (KeyError,FileNotFoundError):
        return None

def cloud_request(table,method='GET',params=None,body=None):
    config=cloud_config()
    if not config:raise RuntimeError('Cloud storage is not configured.')
    base,key,_=config
    url=f'{base}/rest/v1/{table}'
    if params:url+='?'+urlencode(params)
    headers={'apikey':key,'Content-Type':'application/json','Accept':'application/json'}
    if method=='POST':headers['Prefer']='resolution=merge-duplicates,return=representation'
    payload=json.dumps(body).encode('utf-8') if body is not None else None
    try:
        with urlopen(Request(url,data=payload,headers=headers,method=method),timeout=15) as response:
            text=response.read().decode('utf-8')
            return json.loads(text) if text else []
    except HTTPError as exc:
        raise RuntimeError(f'Database returned HTTP {exc.code}. Check Supabase and Streamlit Secrets.') from exc
    except URLError as exc:
        raise RuntimeError('Could not reach the database. Check your connection.') from exc

def load_cloud():
    player_id=cloud_config()[2]
    profiles=cloud_request('tm_profiles',params={'select':'*','id':f'eq.{player_id}'})
    if profiles:
        r=profiles[0]
        st.session_state.profile={
            'player_id':player_id,'name':r['name'],
            'dob':date.fromisoformat(r['dob']) if r.get('dob') else date(2000,1,1),
            'club':r.get('club') or '','coach':r.get('coach') or '',
            'wtn':r.get('wtn') or '','level':r['level']}
        st.session_state.profile_saved=True
    else:st.session_state.profile['player_id']=player_id
    records=cloud_request('tm_assessments',params={'select':'month,ratings','player_id':f'eq.{player_id}'})
    st.session_state.assessments={
        (player_id,r['month']):{k:int(v) for k,v in (r['ratings'] or {}).items()}
        for r in records}

def save_profile(p):
    cloud_request('tm_profiles','POST',params={'on_conflict':'id'},body={
        'id':p['player_id'],'name':p['name'],'dob':p['dob'].isoformat(),
        'club':p['club'],'coach':p['coach'],'wtn':p['wtn'],'level':p['level']})

def save_assessment(player_id,month,ratings):
    cloud_request('tm_assessments','POST',params={'on_conflict':'player_id,month'},body={
        'player_id':player_id,'month':month,'ratings':ratings})

def averages(competencies,ratings):
    domains=list(dict.fromkeys(c['domain'] for c in competencies))
    results={}
    for domain in domains:
        values=[ratings[c['competency_id']] for c in competencies
                if c['domain']==domain and c['competency_id'] in ratings]
        results[domain]=sum(values)/len(values) if values else None
    valid=[v for v in results.values() if v is not None]
    overall=sum(valid)/len(valid) if valid else None
    count=sum(c['competency_id'] in ratings for c in competencies)
    return results,overall,count

def month_label(month):
    return date.fromisoformat(month).strftime('%B %Y')

def player_age(born,on=None):
    on=on or date.today()
    return on.year-born.year-((on.month,on.day)<(born.month,born.day))

def fmt(value,decimal=2,signed=False):
    if value is None:return '—'
    return f'{value:+.{decimal}f}' if signed else f'{value:.{decimal}f}'

def blue_table(headers,rows,numeric_columns=(),bold_last=False,scrollable=False,bold_first=0,gap_column=None):
    """Readable light-blue headers and right-aligned numeric columns."""
    esc=lambda value:html.escape(str(value)) if value is not None else '—'
    head=''.join(f'<th class="{"num" if i in numeric_columns else ""}">{esc(h)}</th>' for i,h in enumerate(headers))
    body=[]
    for row_index,row in enumerate(rows):
        klass=' class="total"' if (bold_last and row_index==len(rows)-1) or row_index<bold_first else ''
        cells=[]
        for i,v in enumerate(row):
            classes=['num'] if i in numeric_columns else []
            if i==gap_column:
                try:
                    gap=float(v)
                    if gap>0:classes.append('gap-positive')
                    elif gap<0:classes.append('gap-negative')
                except (ValueError,TypeError):pass
            cells.append(f'<td class="{" ".join(classes)}">{esc(v)}</td>')
        cells=''.join(cells)
        body.append(f'<tr{klass}>{cells}</tr>')
    st.markdown('<div class="tm-table-wrap'+(' scrollable' if scrollable else '')+'"><table class="tm-table"><thead><tr>'+head+'</tr></thead><tbody>'+''.join(body)+'</tbody></table></div>',unsafe_allow_html=True)

def player_banner():
    """Standard player identification for assessment-related pages.

    TODO: Call on Match Journal, Training Planner and Drill Library when built.
    Do not show on Home or Player Profile.
    """
    p=st.session_state.profile
    name=html.escape(p.get('name') or 'Not entered')
    level=html.escape(p.get('level') or 'Not selected')
    st.markdown(
        f'<div class="tm-player-banner"><strong>Player:</strong> {name}'
        f' &nbsp;|&nbsp; <strong>Player Assessed Level:</strong> {level}</div>',
        unsafe_allow_html=True)

if 'profile' not in st.session_state:
    st.session_state.profile={'player_id':str(uuid.uuid4()),'name':'','dob':date(2000,1,1),
                              'club':'','coach':'','wtn':'','level':'Intermediate'}
if 'profile_saved' not in st.session_state:st.session_state.profile_saved=False
if 'assessments' not in st.session_state:st.session_state.assessments={}
if 'cloud_loaded' not in st.session_state:
    st.session_state.cloud_loaded=False
    if cloud_config():
        try:
            load_cloud()
            st.session_state.cloud_loaded=True
        except (RuntimeError,ValueError) as exc:
            st.session_state.cloud_error=str(exc)
cloud_ready=bool(cloud_config() and st.session_state.cloud_loaded)
if cloud_config() and not cloud_ready:
    st.error('Cloud connection failed: '+st.session_state.get('cloud_error','Restart to retry.'))
    st.stop()

with st.sidebar:
    st.title('🎾 TennisMatrix')
    page=st.radio('Navigate',['Home','Player Profile','Competency Assessment','Assessment History',
                              'Development Dashboard','Match Journal','Training Planner','Drill Library'])
    st.caption('Version 0.6.4 · Cloud storage' if cloud_ready else 'Version 0.6.4 · Test mode (temporary)')

if page=='Home':
    st.markdown('<div class="hero"><h1>Tennis Skills Tracker and Development</h1><p>Understand your game. Track your progress. Train with purpose.</p></div>',unsafe_allow_html=True)
    st.write('Welcome to your tennis development hub.')
    st.subheader('Your development tools')
    features=[('👤 Player Profile','Enter your playing details.'),
              ('📋 Competency Assessment','Assess all 42 competencies.'),
              ('🗓️ Assessment History','Review and compare monthly assessments.'),
              ('📈 Development Dashboard','See current performance, benchmarks and priorities.'),
              ('🎾 Match Journal','Coming soon.'),
              ('⏱️ Training Planner','Coming soon.'),
              ('📚 Drill Library','Coming soon.')]
    for i in range(0,len(features),2):
        cols=st.columns(2)
        for col,(title,desc) in zip(cols,features[i:i+2]):
            with col:
                with st.container(border=True):
                    st.subheader(title)
                    st.write(desc)

elif page=='Player Profile':
    st.title('👤 Player Profile')
    st.info('Cloud storage is connected.' if cloud_ready else 'Test mode: information is temporary. Use test details.')
    p=st.session_state.profile
    with st.form('profile_form'):
        name=st.text_input('Player name',value=p['name'],max_chars=100)
        a,b=st.columns(2)
        with a:
            dob=st.date_input('Date of birth',value=p['dob'],min_value=date(1900,1,1),max_value=date.today())
            club=st.text_input('Club',value=p['club'],max_chars=100)
            level=st.selectbox('Player Assessed Level',['Beginner','Intermediate','Advanced'],
                               index=['Beginner','Intermediate','Advanced'].index(p['level']))
        with b:
            coach=st.text_input('Coach (optional)',value=p['coach'],max_chars=100)
            wtn=st.text_input('World Tennis Number (optional)',value=p['wtn'],max_chars=30)
            st.write(f'**Calculated age:** {player_age(dob)} years')
        submitted=st.form_submit_button('Save profile',type='primary')
    if submitted:
        if not name.strip():st.error('Please enter a player name.')
        else:
            updated={**p,'name':name.strip(),'dob':dob,'club':club.strip(),
                     'coach':coach.strip(),'wtn':wtn.strip(),'level':level}
            try:
                if cloud_ready:save_profile(updated)
            except RuntimeError as exc:st.error(f'Profile NOT saved: {exc}')
            else:
                st.session_state.profile=updated
                st.session_state.profile_saved=True
                st.success('Profile saved permanently.' if cloud_ready else 'Profile saved for this session only.')
    if st.session_state.profile_saved:
        p=st.session_state.profile
        st.subheader('Profile summary')
        blue_table(['Field','Value'],[
            ('Player',p['name']),('Age',f'{player_age(p["dob"])} years'),
            ('Club',p['club'] or 'Not entered'),('Coach',p['coach'] or 'Not entered'),
            ('World Tennis Number',p['wtn'] or 'Not entered'),('Player Assessed Level',p['level'])])

elif page=='Competency Assessment':
    st.title('📋 Competency Assessment')
    player_banner()
    st.info('Assessments are saved in the cloud.' if cloud_ready else 'Test mode: ratings are temporary.')
    try:competencies=load_competencies()
    except (OSError,UnicodeError):
        st.error('Cannot load competencies.csv. Keep it beside TennisMatrix.py in GitHub.')
        st.stop()
    p=st.session_state.profile
    months=[date(y,m,1) for y in range(2026,2030) for m in range(1,13) if (y,m)>=(2026,12)]
    today=date.today()
    default=date(today.year,today.month,1)
    default=max(months[0],min(default,months[-1]))
    month=st.selectbox('Assessment month',months,index=months.index(default),format_func=lambda d:d.strftime('%B %Y'))
    domains=list(dict.fromkeys(c['domain'] for c in competencies))
    domain=st.selectbox('Development domain',domains)
    rows=[c for c in competencies if c['domain']==domain]
    key=(p['player_id'],month.isoformat())
    ratings=st.session_state.assessments.get(key,{})
    labels=['Not rated','1 - Basic','2 - Developing','3 - Competent','4 - Proficient','5 - Mastery']
    level=p['level'].lower()
    next_level={'Beginner':'intermediate','Intermediate':'advanced','Advanced':None}[p['level']]
    if cloud_ready and not st.session_state.profile_saved:
        st.info('Save a Player Profile first, then return here to save assessments.')
    st.caption('Select ratings and click Save this domain before switching domains or months.')
    with st.form('assessment_form'):
        selected={}
        for c in rows:
            details,rating_col=st.columns([3,1],gap='medium',vertical_alignment='top')
            with details:
                st.markdown(f'**{c["competency"]}**')
                st.markdown('**Expected Performance:** '+(c[f'{level}_expectation'] or 'Not available'))
                if next_level:
                    st.markdown('**Progression Target:** '+(c[f'{next_level}_expectation'] or 'Not available'))
                else:st.markdown('**Progression Target:** Competency Achieved')
            with rating_col:
                current=ratings.get(c['competency_id'])
                selected[c['competency_id']]=st.selectbox('Self-rating',labels,
                    index=current if current is not None else 0,key=f'r_{month}_{c["competency_id"]}')
            st.divider()
        save=st.form_submit_button('Save this domain',type='primary')
    if save:
        updated=dict(ratings)
        for cid,label in selected.items():
            if label=='Not rated':updated.pop(cid,None)
            else:updated[cid]=int(label[0])
        if cloud_ready and not st.session_state.profile_saved:
            st.error('Save your Player Profile before saving an assessment.')
        else:
            try:
                if cloud_ready:save_assessment(p['player_id'],month.isoformat(),updated)
            except RuntimeError as exc:st.error(f'Ratings NOT saved: {exc}')
            else:
                st.session_state.assessments[key]=updated
                ratings=updated
                st.success(f'{domain} saved '+('permanently.' if cloud_ready else 'for this session only.'))
    st.subheader('Assessment summary')
    domain_scores,overall,total=averages(competencies,ratings)
    st.progress(total/len(competencies),text=f'{total} of {len(competencies)} competencies rated')
    summary=[]
    for d,v in domain_scores.items():
        count=sum(c['domain']==d and c['competency_id'] in ratings for c in competencies)
        summary.append((d,fmt(v),str(count)))
    summary.append(('Overall Rating',fmt(overall),str(total)))
    blue_table(['Development Domain','Average Rating','Competencies Rated'],summary,numeric_columns=(1,2),bold_last=True)
    if overall is not None:
        if total<len(competencies):st.info('Incomplete assessment: overall rating is provisional.')
    else:st.info('Save some ratings to see your assessment summary.')

elif page=='Assessment History':
    st.title('🗓️ Assessment History')
    player_banner()
    st.write('Review saved months and compare how individual competencies and domains have changed.')
    try:competencies=load_competencies()
    except (OSError,UnicodeError):
        st.error('Cannot load competencies.csv.')
        st.stop()
    player_id=st.session_state.profile['player_id']
    saved={month:ratings for (pid,month),ratings in st.session_state.assessments.items() if pid==player_id}
    months=sorted(saved)
    if not months:
        st.info('No saved assessments yet. Save ratings in Competency Assessment first.')
    else:
        summary=[]
        for m in months:
            _,overall,count=averages(competencies,saved[m])
            summary.append((month_label(m),str(count),fmt(overall),
                            'Complete' if count==len(competencies) else 'Partial'))
        st.subheader('Saved monthly assessments')
        blue_table(['Month','Competencies Rated','Overall Average','Status'],summary,numeric_columns=(1,2))
        selected_month=st.selectbox('Review month',months,index=len(months)-1,format_func=month_label)
        domain_scores,overall,count=averages(competencies,saved[selected_month])
        st.write(f'**{month_label(selected_month)}:** {count} of {len(competencies)} competencies rated')
        blue_table(['Domain','Average'],[(d,fmt(v)) for d,v in domain_scores.items()],numeric_columns=(1,))
        st.subheader('Individual ratings for selected month')
        blue_table(['Domain','Competency','Rating'],[
            (c['domain'],c['competency'],saved[selected_month].get(c['competency_id']))
            for c in competencies],numeric_columns=(2,),scrollable=True)
        if len(months)>=2:
            st.subheader('Compare two months')
            left,right=st.columns(2)
            with left:earlier=st.selectbox('Earlier month',months,index=0,format_func=month_label)
            with right:later=st.selectbox('Later month',months,index=len(months)-1,format_func=month_label)
            if earlier>=later:
                st.info('Select an earlier month on the left and a later month on the right.')
            else:
                old_scores,old_overall,old_count=averages(competencies,saved[earlier])
                new_scores,new_overall,new_count=averages(competencies,saved[later])
                if old_overall is not None and new_overall is not None:
                    st.metric('Change in overall average',fmt(new_overall-old_overall,signed=True))
                if old_count<len(competencies) or new_count<len(competencies):
                    st.warning('At least one month is incomplete. Comparisons may reflect different sets of rated competencies.')
                comparison=[]
                for c in competencies:
                    a=saved[earlier].get(c['competency_id'])
                    b=saved[later].get(c['competency_id'])
                    comparison.append((c['domain'],c['competency'],a,b,
                                       f'{b-a:+d}' if a is not None and b is not None else '—'))
                blue_table(['Domain','Competency',month_label(earlier),month_label(later),'Change'],
                           comparison,numeric_columns=(2,3,4),scrollable=True)
                st.subheader('Domain comparison')
                blue_table(['Domain','Earlier','Later','Change'],[
                    (d,fmt(old_scores[d]),fmt(new_scores[d]),
                     fmt(new_scores[d]-old_scores[d],signed=True)
                     if old_scores[d] is not None and new_scores[d] is not None else '—')
                    for d in old_scores],numeric_columns=(1,2,3))
            st.subheader('Overall progress over time')
            trend=[]
            for m in months:
                _,score,_=averages(competencies,saved[m])
                if score is not None:
                    trend.append({'Month':date.fromisoformat(m).strftime('%b %Y'),'Overall':score})
            if len(trend)>=2:
                order=[r['Month'] for r in trend]
                chart=(alt.Chart(pd.DataFrame(trend))
                       .mark_line(point=True,color='#176a89',strokeWidth=3)
                       .encode(x=alt.X('Month:N',sort=order,title='Assessment month',axis=alt.Axis(labelAngle=-35)),
                               y=alt.Y('Overall:Q',title='Overall rating',scale=alt.Scale(domain=[1,5])),
                               tooltip=['Month:N',alt.Tooltip('Overall:Q',format='.2f')])
                       .properties(height=300))
                st.altair_chart(chart,use_container_width=True)
            st.caption('Each chart point represents one saved month, not a day. Partial assessments can affect comparisons.')


elif page=='Development Dashboard':
    st.title('📈 Development Dashboard')
    player_banner()
    st.write('Your latest saved assessment, development priorities and progress against your playing-level benchmark.')
    try:competencies=load_competencies()
    except (OSError,UnicodeError):
        st.error('Cannot load competencies.csv. Keep it beside TennisMatrix.py in GitHub.')
        st.stop()
    profile=st.session_state.profile
    player_id=profile['player_id']
    saved={month:ratings for (pid,month),ratings in st.session_state.assessments.items() if pid==player_id}
    months=sorted(m for m,ratings in saved.items() if ratings)
    if not months:
        st.info('No assessment ratings saved yet. Complete and save some ratings in Competency Assessment to activate the dashboard.')
    else:
        st.markdown('#### Assessment Month')
        chosen=st.selectbox('Assessment month',months,index=len(months)-1,format_func=month_label,label_visibility='collapsed')
        ratings=saved[chosen]
        domains,overall,count=averages(competencies,ratings)
        assessed_level=profile['level']
        benchmark={'Beginner':2.0,'Intermediate':3.5,'Advanced':4.5}[assessed_level]
        complete=count==len(competencies)
        recommended=('Beginner' if overall<2.5 else 'Advanced' if overall>4.5 else 'Intermediate') if overall is not None and complete else None
        st.caption(f'Player: {profile["name"] or "Test player"}  |  Assessment: {month_label(chosen)}')
        with st.container(key='dashboard-metrics'):
            cols=st.columns(4)
            cols[0].metric('Overall Rating',fmt(overall))
            cols[1].metric('Player Assessed Level',assessed_level)
            cols[2].metric('Recommended Level',recommended or 'Pending')
            cols[3].metric('Competencies Rated',f'{count}/{len(competencies)}')
        if not complete:
            st.warning('This assessment is incomplete. A Recommended Level will appear once all 42 competencies have ratings. Domain scores shown below are provisional.')
        else:
            st.caption('Recommended Level is calculated from the overall average: below 2.5 Beginner; 2.5–4.5 Intermediate; above 4.5 Advanced. This is an assessment guide, not a formal playing classification.')
        st.subheader('Domain performance against benchmark')
        st.caption(f'Benchmark for Player Assessed Level ({assessed_level}): {benchmark:.1f}. Gaps are calculated as rating minus benchmark.')
        domain_rows=[]
        for domain,value in domains.items():
            gap=value-benchmark if value is not None else None
            domain_rows.append((domain,fmt(value),fmt(benchmark),fmt(gap,signed=True)))
        blue_table(['Development Domain','Rating','Benchmark','Gap'],domain_rows,numeric_columns=(1,2,3),gap_column=3)
        labels=list(domains)
        scores=[domains[d] for d in labels]
        if any(value is not None for value in scores):
            # Missing domain ratings stay missing, rather than appearing as zero.
            theta=labels+[labels[0]]
            benchmark_values=[benchmark]*len(theta)
            radar=go.Figure()
            radar.add_trace(go.Scatterpolar(r=benchmark_values,theta=theta,
                fill='toself',name='Assessed-level benchmark',
                line=dict(color='#d62828',width=3),fillcolor='rgba(214,40,40,0.08)'))
            radar.add_trace(go.Scatterpolar(r=scores+[scores[0]],theta=theta,
                connectgaps=False,fill='toself' if all(v is not None for v in scores) else 'none',
                name='Current rating',line=dict(color='#167c9b',width=3),
                fillcolor='rgba(22,124,155,0.20)'))
            radar.update_layout(polar=dict(radialaxis=dict(visible=True,range=[0,5],dtick=1)),
                showlegend=True,margin=dict(l=75,r=75,t=30,b=35),height=480)
            st.plotly_chart(radar,use_container_width=True)
            if any(v is None for v in scores):
                st.caption('Unrated domains are omitted from the current-rating shape; no zero scores are assumed.')
        st.subheader('Development priorities')
        rated=[(c['domain'],c['competency'],ratings[c['competency_id']])
               for c in competencies if c['competency_id'] in ratings]
        if rated:
            lowest=sorted(rated,key=lambda r:(r[2],r[0],r[1]))[:10]
            blue_table(['Domain','Competency','Rating'],lowest,numeric_columns=(2,),bold_first=5)
            st.caption('These are the ten lowest rated individual competencies; the first five are bold. Ties are shown alphabetically. They are potential training priorities, not automatic drill recommendations.')
            strongest=sorted(rated,key=lambda r:(-r[2],r[0],r[1]))[:5]
            with st.expander('View highest rated competencies'):
                blue_table(['Domain','Competency','Rating'],strongest,numeric_columns=(2,))
        if len(months)>=2:
            st.subheader('Overall progress by month')
            trend=[]
            for month in months:
                _,score,n=averages(competencies,saved[month])
                if score is not None:
                    trend.append({'Month':date.fromisoformat(month).strftime('%b %Y'),'Overall':score,'Rated':n})
            if len(trend)>=2:
                order=[r['Month'] for r in trend]
                chart=(alt.Chart(pd.DataFrame(trend))
                    .mark_line(point=True,color='#217b92',strokeWidth=3)
                    .encode(x=alt.X('Month:N',sort=order,title='Assessment month',axis=alt.Axis(labelAngle=-35)),
                            y=alt.Y('Overall:Q',title='Overall rating',scale=alt.Scale(domain=[1,5])),
                            tooltip=['Month:N',alt.Tooltip('Overall:Q',format='.2f'),'Rated:Q'])
                    .properties(height=280))
                st.altair_chart(chart,use_container_width=True)
            st.caption('Partial months are included in the trend; changes in the number of rated competencies can affect comparisons.')
        else:
            st.info('Save another monthly assessment to see a progress chart.')

else:
    st.title(page)
    st.info('This section is planned for a future version.')

st.divider()
st.caption('TennisMatrix · Version 0.6.4 · '+('Permanent cloud storage connected' if cloud_ready else 'Temporary test mode'))
