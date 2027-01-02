"""TennisMatrix 0.9B.1: Read-only Drill Library with development priority filter."""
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
.tm-table-wrap.five-rows{height:255px;max-height:255px;overflow-y:auto}
/* Blue-on-blue section headings within the Match Journal form. */
div[data-testid="stForm"] div[data-testid="stExpander"] summary{background:#cde9f9;border-radius:7px;color:#163b55;font-weight:700}
div[data-testid="stForm"] div[data-testid="stExpander"] summary p{color:#163b55;font-weight:700}
.tm-table{width:100%;border-collapse:collapse;font-size:.93rem}
.tm-table th{background:#cde9f9;color:#163b55;font-weight:700;text-align:left;padding:.65rem .75rem;border-bottom:2px solid #8bbbd5;white-space:nowrap}
.tm-table td{padding:.55rem .75rem;border-bottom:1px solid #dbe8ef;vertical-align:top}
.tm-table tbody tr:nth-child(even){background:#f0f8fd}
.tm-table .num{text-align:right;font-variant-numeric:tabular-nums}
.tm-table .total{font-weight:700;background:#e0f0fb}
.tm-table td.gap-positive{color:#18743c;font-weight:700}
.tm-table td.gap-negative{color:#c62828;font-weight:700}
.tm-table td.status-scheduled{color:#18743c;font-weight:700}
.tm-table td.status-unscheduled{color:#c62828;font-weight:700}
.st-key-dashboard-metrics [data-testid="stMetricValue"]{font-weight:800}
.tm-player-banner{background:#d8eefb;border:1px solid #a4d0e8;border-radius:9px;color:#174765;padding:.8rem 1rem;margin:.35rem 0 1.1rem;font-size:1rem}
</style>""",unsafe_allow_html=True)

@st.cache_data
def load_competencies():
    with (Path(__file__).resolve().parent/'competencies.csv').open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

DRILL_COLUMNS=['Skill','Level','#','Drill Name','Purpose','Drill Description',
               'Drill ID','Domain','Skill Key','Session Block','Minutes','Intensity','Success Measure']

@st.cache_data
def load_drills():
    path=Path(__file__).resolve().parent/'drills.csv'
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        missing=[col for col in DRILL_COLUMNS if col not in (reader.fieldnames or [])]
        if missing:
            raise ValueError('drills.csv is missing columns: '+', '.join(missing))
        drills=[{k:(v or '').strip() for k,v in row.items() if k is not None}
                for row in reader if (row.get('Drill ID') or '').strip()]
    ids=[(d['Skill Key'],d['Level'],d['Drill ID']) for d in drills]
    if len(ids)!=len(set(ids)):
        raise ValueError('drills.csv contains duplicate composite drill identifiers.')
    return drills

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

def blue_table(headers,rows,numeric_columns=(),bold_last=False,scrollable=False,bold_first=0,gap_column=None,five_rows=False,status_column=None):
    """Readable light-blue headers and right-aligned numeric columns."""
    esc=lambda value:html.escape(str(value)) if value is not None else '—'
    head=''.join(f'<th class="{"num" if i in numeric_columns else ""}">{esc(h)}</th>' for i,h in enumerate(headers))
    body=[]
    for row_index,row in enumerate(rows):
        klass=' class="total"' if (bold_last and row_index==len(rows)-1) or row_index<bold_first else ''
        cells=[]
        for i,v in enumerate(row):
            classes=['num'] if i in numeric_columns else []
            if i==status_column:
                if v=='Scheduled':classes.append('status-scheduled')
                elif v in ('Not Scheduled','No matching drill'):classes.append('status-unscheduled')
            if i==gap_column:
                try:
                    gap=float(v)
                    if gap>0:classes.append('gap-positive')
                    elif gap<0:classes.append('gap-negative')
                except (ValueError,TypeError):pass
            cells.append(f'<td class="{" ".join(classes)}">{esc(v)}</td>')
        cells=''.join(cells)
        body.append(f'<tr{klass}>{cells}</tr>')
    st.markdown('<div class="tm-table-wrap'+(' scrollable' if scrollable else '')+(' five-rows' if five_rows else '')+'"><table class="tm-table"><thead><tr>'+head+'</tr></thead><tbody>'+''.join(body)+'</tbody></table></div>',unsafe_allow_html=True)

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
                              'Development Dashboard','Match Journal','Match History','Training Planner','Drill Library'])
    st.caption('Version 0.9B.1 · Cloud storage' if cloud_ready else 'Version 0.9B.1 · Test mode (temporary)')

if page=='Home':
    st.markdown('<div class="hero"><h1>Tennis Skills Tracker and Development</h1><p>Understand your game. Track your progress. Train with purpose.</p></div>',unsafe_allow_html=True)
    st.write('Welcome to your tennis development hub.')
    st.subheader('Your development tools')
    features=[('👤 Player Profile','Enter your playing details.'),
              ('📋 Competency Assessment','Assess all 42 competencies.'),
              ('🗓️ Assessment History','Review and compare monthly assessments.'),
              ('📈 Development Dashboard','See current performance, benchmarks and priorities.'),
              ('🎾 Match Journal','Record and reflect on your matches.'),
              ('📚 Match History','Review your results and match performance.'),
              ('⏱️ Training Planner','Create a personalised training session preview.'),
              ('📚 Drill Library','Search exercises for your development needs.')]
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
        blue_table(['Month','Competencies Rated','Overall Average','Status'],list(reversed(summary)),numeric_columns=(1,2),scrollable=True,five_rows=True)
        selected_month=st.selectbox('Review month',months,index=len(months)-1,format_func=month_label)
        domain_scores,overall,count=averages(competencies,saved[selected_month])
        st.write(f'**{month_label(selected_month)}:** {count} of {len(competencies)} competencies rated')
        domain_items=list(domain_scores.items())
        paired=[]
        for i in range(0,len(domain_items),2):
            left_domain,left_rating=domain_items[i]
            right_domain,right_rating=domain_items[i+1] if i+1<len(domain_items) else ('',None)
            paired.append((left_domain,fmt(left_rating),right_domain,fmt(right_rating) if right_domain else ''))
        blue_table(['Development Domain','Average','Development Domain','Average'],paired,numeric_columns=(1,3))
        domain_options=['All Domains']+list(domain_scores)
        st.subheader('Individual ratings for selected month')
        individual_domain=st.selectbox('Filter Individual Ratings by Domain',domain_options,key='individual_history_domain')
        blue_table(['Domain','Competency','Rating'],[
            (c['domain'],c['competency'],saved[selected_month].get(c['competency_id']))
            for c in competencies if individual_domain=='All Domains' or c['domain']==individual_domain],numeric_columns=(2,),scrollable=True)
        if len(months)>=2:
            st.subheader('Compare two months')
            left,right=st.columns(2)
            with left:earlier=st.selectbox('Earlier month',months,index=0,format_func=month_label)
            with right:later=st.selectbox('Later month',months,index=len(months)-1,format_func=month_label)
            compare_domain=st.selectbox('Filter Compare Two Months by Domain',domain_options,key='compare_history_domain')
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
                    if compare_domain!='All Domains' and c['domain']!=compare_domain:continue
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
                    for d in old_scores if compare_domain=='All Domains' or d==compare_domain],numeric_columns=(1,2,3))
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


elif page=='Match Journal':
    st.title('🎾 Match Journal')
    player_banner()
    st.caption('Record a match, reflect on performance, and link as many competency observations as you need.')
    try:
        competencies=load_competencies()
    except (OSError,UnicodeError):
        st.error('Cannot load competencies.csv.');st.stop()
    pid=st.session_state.profile['player_id']
    if cloud_ready and not st.session_state.profile_saved:
        st.warning('Save your Player Profile before recording matches.');st.stop()
    if 'test_matches' not in st.session_state:st.session_state.test_matches={}
    if 'test_match_observations' not in st.session_state:st.session_state.test_match_observations={}
    if cloud_ready:
        try:
            matches=cloud_request('tm_matches',params={'select':'*','player_id':f'eq.{pid}','order':'match_date.desc'})
            observations=cloud_request('tm_match_observations',params={'select':'*','match_id':f'in.({",".join(m["id"] for m in matches)})'}) if matches else []
        except RuntimeError as exc:
            st.error(f'Unable to load Match Journal: {exc}. Check that the new SQL has been run.');st.stop()
    else:
        matches=list(st.session_state.test_matches.values())
        observations=list(st.session_state.test_match_observations.values())
    match_map={m['id']:m for m in matches}
    st.subheader('Match history')
    if matches:
        blue_table(['Date','Opponent','Format','Result','Scoring'],[
            (m['match_date'],m.get('opponent') or 'Not entered',m['match_format'],m['result'],m['scoring_format'])
            for m in sorted(matches,key=lambda x:x['match_date'],reverse=True)],scrollable=True,five_rows=True)
    else:st.info('No matches recorded yet. Start with a new match below.')
    options=['New match']+[m['id'] for m in sorted(matches,key=lambda x:x['match_date'],reverse=True)]
    chosen_match=st.selectbox('Create or edit a match',options,format_func=lambda x:'New match' if x=='New match' else
        f"{match_map[x]['match_date']} | {match_map[x].get('opponent') or 'Opponent not entered'} | {match_map[x]['result']}")
    m=match_map.get(chosen_match,{})
    current_obs=[o for o in observations if o['match_id']==chosen_match]
    ratings=['Not Rated','Below Expectations','Met Expectations','Above Expectations']
    rating_to_int={'Not Rated':None,'Below Expectations':1,'Met Expectations':2,'Above Expectations':3}
    int_to_rating={v:k for k,v in rating_to_int.items()}
    competency_options={f"{c['domain']} | {c['competency']}":c['competency_id'] for c in competencies}
    id_to_label={v:k for k,v in competency_options.items()}
    default_obs=[{'Competency':id_to_label.get(o['competency_id'],''),
                  'Type':o['observation_type'],'Observation':o.get('observation',''),
                  'Priority':o['priority']} for o in current_obs]
    if not default_obs:default_obs=[{'Competency':'','Type':'Needs Improvement','Observation':'','Priority':'Medium'}]
    with st.form(f'match_form_{chosen_match}',enter_to_submit=False):
        with st.expander('1. Match information',expanded=True):
            c1,c2=st.columns(2)
            with c1:
                match_date=st.date_input('Match date',value=date.fromisoformat(m['match_date']) if m else date.today())
                opponent=st.text_input('Opponent / opposing team (optional)',value=m.get('opponent',''))
                match_format=st.selectbox('Format',['Singles','Doubles'],index=['Singles','Doubles'].index(m.get('match_format','Singles')))
                match_type=st.selectbox('Match type',['Social','Club','Tournament','League','Coaching','Other'],index=['Social','Club','Tournament','League','Coaching','Other'].index(m.get('match_type','Social')))
            with c2:
                surface=st.selectbox('Surface',['Not specified','Hard','Grass','Clay','Synthetic','Other'],index=['Not specified','Hard','Grass','Clay','Synthetic','Other'].index(m.get('surface') or 'Not specified'))
                venue=st.text_input('Venue (optional)',value=m.get('venue',''))
                partner=st.text_input('Doubles partner (optional)',value=m.get('partner',''))
        with st.expander('2. Match result and flexible scoring',expanded=True):
            score_formats=['Standard sets','Short sets','Match tiebreak','Timed match','Other / custom']
            score_format=st.selectbox('Scoring format',score_formats,index=score_formats.index(m.get('scoring_format','Standard sets')))
            results=['Win','Loss','Draw','Retired','Unfinished']
            result=st.selectbox('Result',results,index=results.index(m.get('result','Win')))
            st.caption('Scores are optional free-text entries, so you can enter 6-4, 4-3(7-5), 10-8, or your own format.')
            sc=st.columns(4)
            set1=sc[0].text_input('Set 1',value=m.get('set1',''))
            set2=sc[1].text_input('Set 2',value=m.get('set2',''))
            set3=sc[2].text_input('Set 3',value=m.get('set3',''))
            mtb=sc[3].text_input('Match tiebreak',value=m.get('match_tiebreak',''))
            duration=st.number_input('Duration (minutes, 0 if unknown)',min_value=0,max_value=1000,value=int(m.get('duration_minutes') or 0))
            result_notes=st.text_area('Scoring / result notes',value=m.get('result_notes',''))
        with st.expander('3. Match performance',expanded=True):
            st.caption('Relative to your normal standard. Not Rated is the default and does not affect monthly competency ratings.')
            technical=st.selectbox('Technical execution',ratings,index=ratings.index(int_to_rating.get(m.get('technical'),'Not Rated')))
            tactical=st.selectbox('Tactical decision-making',ratings,index=ratings.index(int_to_rating.get(m.get('tactical'),'Not Rated')))
            mental=st.selectbox('Mental performance',ratings,index=ratings.index(int_to_rating.get(m.get('mental'),'Not Rated')))
        with st.expander('4. Match reflection'):
            went_well=st.text_area('What went well?',value=m.get('went_well',''))
            needs_work=st.text_area('What needs improvement?',value=m.get('needs_work',''))
            turning_point=st.text_area('Key turning point',value=m.get('turning_point',''))
            lessons=st.text_area('Lessons learned',value=m.get('lessons',''))
            next_focus=st.text_area('Next match focus',value=m.get('next_focus',''))
        with st.expander('5. Competency connections',expanded=True):
            st.caption('Add or remove rows freely. Select a competency, type, observation and priority. Blank rows are ignored.')
            edited=st.data_editor(pd.DataFrame(default_obs),num_rows='dynamic',hide_index=True,
                key=f'observations_{chosen_match}',use_container_width=True,
                column_config={
                    'Competency':st.column_config.SelectboxColumn('Competency',options=['']+list(competency_options)),
                    'Type':st.column_config.SelectboxColumn('Type',options=['Strength','Needs Improvement']),
                    'Observation':st.column_config.TextColumn('Observation'),
                    'Priority':st.column_config.SelectboxColumn('Priority',options=['Low','Medium','High'])})
        st.markdown('<div class="tm-player-banner"><strong>6. Review and Save</strong></div>',unsafe_allow_html=True)
        st.caption('Check the match details above, then save. Existing matches can be reopened and edited from Match history.')
        submitted=st.form_submit_button('Save match',type='primary')
    if submitted:
        valid_obs=[]
        errors=[]
        for rownum,(_,row) in enumerate(edited.fillna('').iterrows(),start=1):
            label=str(row['Competency']).strip()
            if not label:
                if any(str(row[c]).strip() for c in ['Observation']):errors.append(f'Observation row {rownum}: choose a competency.')
                continue
            if label not in competency_options:errors.append(f'Observation row {rownum}: invalid competency.');continue
            if row['Type'] not in ('Strength','Needs Improvement') or row['Priority'] not in ('Low','Medium','High'):
                errors.append(f'Observation row {rownum}: choose a type and priority.');continue
            valid_obs.append({'id':str(uuid.uuid4()),'match_id':chosen_match if chosen_match!='New match' else '',
                'competency_id':competency_options[label],'observation_type':row['Type'],
                'observation':str(row['Observation']).strip(),'priority':row['Priority']})
        if errors:
            for error in errors:st.error(error)
        else:
            match_id=chosen_match if chosen_match!='New match' else str(uuid.uuid4())
            record={'id':match_id,'player_id':pid,'match_date':match_date.isoformat(),
                'opponent':opponent.strip(),'match_format':match_format,'match_type':match_type,
                'surface':'' if surface=='Not specified' else surface,'venue':venue.strip(),
                'partner':partner.strip(),'scoring_format':score_format,'result':result,
                'set1':set1.strip(),'set2':set2.strip(),'set3':set3.strip(),
                'match_tiebreak':mtb.strip(),'duration_minutes':duration or None,
                'result_notes':result_notes.strip(),'technical':rating_to_int[technical],
                'tactical':rating_to_int[tactical],'mental':rating_to_int[mental],
                'went_well':went_well.strip(),'needs_work':needs_work.strip(),
                'turning_point':turning_point.strip(),'lessons':lessons.strip(),'next_focus':next_focus.strip()}
            for o in valid_obs:o['match_id']=match_id
            try:
                if cloud_ready:
                    cloud_request('tm_matches','POST',params={'on_conflict':'id'},body=record)
                    # Replacing observations after the parent match is saved.
                    if chosen_match!='New match':
                        cloud_request('tm_match_observations','DELETE',params={'match_id':f'eq.{match_id}'})
                    if valid_obs:cloud_request('tm_match_observations','POST',body=valid_obs)
                else:
                    st.session_state.test_matches[match_id]=record
                    st.session_state.test_match_observations={k:v for k,v in st.session_state.test_match_observations.items() if v['match_id']!=match_id}
                    st.session_state.test_match_observations.update({o['id']:o for o in valid_obs})
            except RuntimeError as exc:
                st.error(f'Match save incomplete: {exc}. Check Supabase before retrying.')
            else:
                st.success('Match saved permanently.' if cloud_ready else 'Match saved for this session only.')
                st.rerun()

elif page=='Match History':
    st.title('📚 Match History')
    player_banner()
    st.write('Review and filter past matches. This screen is read-only; edit records in Match Journal.')
    pid=st.session_state.profile['player_id']
    if cloud_ready:
        try:
            matches=cloud_request('tm_matches',params={'select':'*','player_id':f'eq.{pid}','order':'match_date.desc'})
        except RuntimeError as exc:
            st.error(f'Unable to load match history: {exc}');st.stop()
    else:
        matches=[m for m in st.session_state.get('test_matches',{}).values() if m['player_id']==pid]
    if not matches:
        st.info('No saved matches yet. Add your first match in Match Journal.')
    else:
        st.subheader('Filter matches')
        dmin=min(date.fromisoformat(m['match_date']) for m in matches)
        dmax=max(date.fromisoformat(m['match_date']) for m in matches)
        c1,c2=st.columns(2)
        start=c1.date_input('From date',value=dmin,key='history_start')
        end=c2.date_input('To date',value=dmax,key='history_end')
        c1,c2,c3,c4=st.columns(4)
        fmt_filter=c1.selectbox('Format',['All','Singles','Doubles'])
        result_filter=c2.selectbox('Result',['All','Win','Loss','Draw','Retired','Unfinished'])
        surface_filter=c3.selectbox('Surface',['All','Hard','Grass','Clay','Synthetic','Other','Not specified'])
        type_filter=c4.selectbox('Match type',['All','Social','Club','Tournament','League','Coaching','Other'])
        filtered=[m for m in matches if start<=date.fromisoformat(m['match_date'])<=end
            and (fmt_filter=='All' or m['match_format']==fmt_filter)
            and (result_filter=='All' or m['result']==result_filter)
            and (surface_filter=='All' or (m.get('surface') or 'Not specified')==surface_filter)
            and (type_filter=='All' or m['match_type']==type_filter)]
        filtered.sort(key=lambda m:(m['match_date'],m['id']),reverse=True)
        wins=sum(m['result']=='Win' for m in filtered)
        losses=sum(m['result']=='Loss' for m in filtered)
        decided=wins+losses
        c1,c2,c3,c4=st.columns(4)
        c1.metric('Matches Played',len(filtered))
        c2.metric('Wins',wins)
        c3.metric('Losses',losses)
        c4.metric('Win Percentage',f'{wins/decided:.0%}' if decided else 'N/A')
        st.caption('Win percentage uses completed wins and losses only; draws, retirements and unfinished matches are excluded.')
        rating_names={None:'Not Rated',1:'Below Expectations',2:'Met Expectations',3:'Above Expectations'}
        def score_display(m):
            return ', '.join(str(m.get(k) or '') for k in ['set1','set2','set3','match_tiebreak'] if m.get(k)) or '—'
        st.subheader('Match summary')
        if filtered:
            history_rows=[(m['match_date'],m.get('opponent') or '—',m['match_format'],m['result'],score_display(m),
                 rating_names.get(m.get('technical'),'Not Rated'),rating_names.get(m.get('tactical'),'Not Rated'),
                 rating_names.get(m.get('mental'),'Not Rated')) for m in filtered]
            event=st.dataframe(pd.DataFrame(history_rows,columns=['Date','Opponent','Format','Result','Score','Technical','Tactical','Mental']),
                hide_index=True,use_container_width=True,height=390,on_select='rerun',selection_mode='single-row',key='match_history_click')
            chosen_rows=event.selection.rows
            st.subheader('Detailed match review')
            if not chosen_rows:
                st.info('Click a row in the match summary above to view its details.')
                st.stop()
            m=filtered[chosen_rows[0]]
            selected=m['id']
            blue_table(['Field','Value'],[
                ('Date',m['match_date']),('Opponent',m.get('opponent') or '—'),
                ('Format',m['match_format']),('Match type',m['match_type']),
                ('Surface',m.get('surface') or 'Not specified'),('Venue',m.get('venue') or '—'),
                ('Partner',m.get('partner') or '—'),('Result',m['result']),
                ('Scoring format',m['scoring_format']),('Score',score_display(m)),
                ('Duration',f"{m['duration_minutes']} minutes" if m.get('duration_minutes') else '—'),
                ('Result notes',m.get('result_notes') or '—')])
            st.subheader('Match performance')
            blue_table(['Area','Rating'],[
                ('Technical',rating_names.get(m.get('technical'),'Not Rated')),
                ('Tactical',rating_names.get(m.get('tactical'),'Not Rated')),
                ('Mental',rating_names.get(m.get('mental'),'Not Rated'))])
            st.subheader('Match reflections')
            blue_table(['Prompt','Reflection'],[
                ('What went well?',m.get('went_well') or '—'),
                ('What needs improvement?',m.get('needs_work') or '—'),
                ('Key turning point',m.get('turning_point') or '—'),
                ('Lessons learned',m.get('lessons') or '—'),
                ('Next match focus',m.get('next_focus') or '—')])
            st.subheader('Competency observations')
            if cloud_ready:
                try:
                    obs=cloud_request('tm_match_observations',params={'select':'*','match_id':f'eq.{selected}'})
                except RuntimeError as exc:
                    st.error(f'Could not load observations: {exc}');obs=[]
            else:
                obs=[o for o in st.session_state.get('test_match_observations',{}).values() if o['match_id']==selected]
            try:
                competency_names={c['competency_id']:f"{c['domain']} | {c['competency']}" for c in load_competencies()}
            except (OSError,UnicodeError):competency_names={}
            if obs:
                blue_table(['Competency','Type','Observation','Priority'],[
                    (competency_names.get(o['competency_id'],o['competency_id']),
                     o['observation_type'],o.get('observation') or '—',o['priority']) for o in obs],scrollable=True)
            else:st.info('No competency observations recorded for this match.')
        else:st.info('No matches match the selected filters.')

elif page=='Drill Library':
    st.title('📚 Drill Library')
    player_banner()
    st.caption('Read-only reference library. Find exercises by competency, playing level, intensity and time.')
    try:
        drills=load_drills()
    except FileNotFoundError:
        st.warning('Drill data not yet installed. Export the Extended Drills sheet from your Excel workbook as CSV, name it drills.csv, and upload it beside TennisMatrix.py in GitHub.')
        st.stop()
    except (ValueError,OSError,UnicodeError) as exc:
        st.error(f'Unable to load drills.csv: {exc}')
        st.stop()
    if not drills:
        st.warning('drills.csv contains no drills yet. Import your Extended Drills worksheet to activate this page.')
        st.stop()
    st.markdown('<div class="tm-player-banner"><strong>Find a Drill</strong></div>',unsafe_allow_html=True)
    profile=st.session_state.profile
    level_options=['All','Beginner','Intermediate','Advanced']
    default_level=profile.get('level','Intermediate')
    mode=st.radio('Library view',['All drills','My Development Priorities'],horizontal=True)
    focus_keys=set()
    if mode=='My Development Priorities':
        try:
            competencies=load_competencies()
        except (OSError,UnicodeError):
            st.error('Cannot load competencies.csv to calculate priorities.');st.stop()
        player_id=profile['player_id']
        saved={month:ratings for (pid,month),ratings in st.session_state.assessments.items()
               if pid==player_id and ratings}
        if not saved:
            st.info('No saved assessment ratings yet. Save a competency assessment to identify priorities.')
        else:
            latest=max(saved)
            current=saved[latest]
            rated=[(int(current[c['competency_id']]),c['domain'],c['competency'])
                   for c in competencies if c['competency_id'] in current]
            rated.sort(key=lambda x:(x[0],x[1],x[2]))
            focus_keys={f'{domain}|{skill}' for _,domain,skill in rated[:10]}
            st.caption(f'Using your ten lowest-rated competencies from {month_label(latest)}. '
                       'Only skills with matching drills will appear.')
            if rated:
                blue_table(['Priority skill','Rating'],[(f'{d} | {skill}',str(score))
                           for score,d,skill in rated[:10]],numeric_columns=(1,))
    a,b,c=st.columns([1,2,1])
    level=a.selectbox('Player Level',level_options,index=level_options.index(default_level) if default_level in level_options else 0)
    search=b.text_input('Search Drills',placeholder='Name or keyword...')
    intensity=c.selectbox('Intensity',['All','Low','Medium','High'])
    a,b=st.columns(2)
    skills=sorted({d['Skill'] for d in drills if d['Skill']})
    skill=a.selectbox('Competency / Skill',['All']+skills)
    blocks=sorted({d['Session Block'] for d in drills if d['Session Block']})
    block=b.selectbox('Session Block',['All']+blocks)
    needle=search.casefold().strip()
    filtered=[]
    for d in drills:
        if mode=='My Development Priorities' and d['Skill Key'] not in focus_keys:continue
        if skill!='All' and d['Skill']!=skill:continue
        if level!='All' and d['Level']!=level:continue
        if block!='All' and d['Session Block']!=block:continue
        if intensity!='All' and d['Intensity']!=intensity:continue
        if needle and not any(needle in d[k].casefold() for k in
            ['Drill ID','Drill Name','Purpose','Drill Description','Skill']):continue
        filtered.append(d)
    st.markdown('<div class="tm-player-banner"><strong>Drill Results</strong></div>',unsafe_allow_html=True)
    st.write(f'**{len(filtered)} matching drills** out of {len(drills)} in the library')
    if not filtered:
        st.info('No drills match these filters. Try another level, domain or search term.')
    else:
        result_rows=[(d['Drill ID'],d['Drill Name'],d['Skill'],d['Level'],d['Minutes'],d['Intensity']) for d in filtered]
        event=st.dataframe(pd.DataFrame(result_rows,columns=['Drill ID','Drill Name','Competency','Level','Minutes','Intensity']),
            hide_index=True,use_container_width=True,height=250,on_select='rerun',selection_mode='single-row',key='drill_results_click')
        st.markdown('**Drill Details**')
        if not event.selection.rows:
            st.info('Click a row in Drill Results above to view the drill details.')
            st.stop()
        d=filtered[event.selection.rows[0]]
        st.subheader(d['Drill Name'])
        blue_table(['Field','Details'],[
            ('Drill ID',d['Drill ID']),('Development Domain',d['Domain']),
            ('Competency',d['Skill']),('Level',d['Level']),
            ('Drill Number',d['#']),('Purpose',d['Purpose']),
            ('Session Block',d['Session Block']),('Minutes',d['Minutes']),
            ('Intensity',d['Intensity'])])
        blue_table(['How to Run the Drill','Success Measure'],[
            (d['Drill Description'] or 'No description provided.',
             d['Success Measure'] or 'Not specified.')])
        st.caption('Reference only: selecting a drill does not change your assessment or create a training session.')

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

elif page=='Training Planner':
    st.title('⏱️ Training Planner')
    player_banner()
    st.caption('Version 0.9B.1: preview suggested training sessions. Plans are not saved yet.')
    try:
        competencies=load_competencies()
        drills=load_drills()
    except (OSError,ValueError,UnicodeError) as exc:
        st.error(f'Cannot load training reference data: {exc}');st.stop()
    profile=st.session_state.profile
    pid=profile['player_id']
    st.markdown('<div class="tm-player-banner"><strong>1. Training Preferences</strong></div>',unsafe_allow_html=True)
    a,b,c=st.columns(3)
    session_date=a.date_input('Session date',value=date.today())
    duration=b.selectbox('Session duration (minutes)',[30,45,60,90],index=2)
    focus=c.selectbox('Training Focus',['Assisted','Automatic','Manual'])
    a,b=st.columns(2)
    intensity=a.selectbox('Training intensity',['Low','Medium','High'],index=1)
    training_format=b.selectbox('Training format',['Individual','Partner','Group'])
    st.markdown('<div class="tm-player-banner"><strong>2. Development Priorities</strong></div>',unsafe_allow_html=True)
    saved={month:ratings for (player,month),ratings in st.session_state.assessments.items() if player==pid and ratings}
    scores={}
    if saved:
        latest=max(saved)
        for c in competencies:
            v=saved[latest].get(c['competency_id'])
            if v is not None:scores[c['competency_id']]=int(v)
    match_counts={}
    if cloud_ready:
        try:
            matches=cloud_request('tm_matches',params={'select':'id','player_id':f'eq.{pid}'})
            if matches:
                ids=','.join(m['id'] for m in matches)
                obs=cloud_request('tm_match_observations',params={'select':'competency_id,observation_type,priority','match_id':f'in.({ids})'})
                for o in obs:
                    if o['observation_type']=='Needs Improvement':
                        cid=o['competency_id']
                        match_counts[cid]=match_counts.get(cid,0)+{'Low':1,'Medium':2,'High':3}.get(o.get('priority'),1)
        except RuntimeError as exc:st.warning(f'Match observations unavailable: {exc}')
    else:
        match_ids={m['id'] for m in st.session_state.get('test_matches',{}).values() if m.get('player_id')==pid}
        for o in st.session_state.get('test_match_observations',{}).values():
            if o.get('match_id') in match_ids and o.get('observation_type')=='Needs Improvement':
                cid=o['competency_id'];match_counts[cid]=match_counts.get(cid,0)+{'Low':1,'Medium':2,'High':3}.get(o.get('priority'),1)
    # Reserve places for match-observed weaknesses and assessment priorities.
    by_id={c['competency_id']:c for c in competencies}
    match_ranked=sorted((by_id[cid] for cid in match_counts if cid in by_id),
                        key=lambda c:(-match_counts[c['competency_id']],c['domain'],c['competency']))
    assessment_ranked=sorted((by_id[cid] for cid in scores if cid in by_id),
                             key=lambda c:(scores[c['competency_id']],c['domain'],c['competency']))
    suggested=[]
    def add_priority(c):
        if c not in suggested:suggested.append(c)
    for c in match_ranked[:3]:add_priority(c)
    for c in assessment_ranked[:2]:add_priority(c)
    for c in match_ranked+assessment_ranked:
        if len(suggested)>=5:break
        add_priority(c)
    labels={f"{c['domain']} | {c['competency']}":c for c in competencies}
    proposed=[f"{c['domain']} | {c['competency']}" for c in suggested]
    if suggested:
        blue_table(['Suggested competency','Assessment rating','Match weakness score','Source'],[
            (f"{c['domain']} | {c['competency']}",scores.get(c['competency_id'],'—'),
             match_counts.get(c['competency_id'],0),
             'Assessment + Match Journal' if c['competency_id'] in scores and c['competency_id'] in match_counts
             else 'Match Journal' if c['competency_id'] in match_counts else 'Assessment')
            for c in suggested],numeric_columns=(1,2))
        st.caption('Up to three places are reserved for match weaknesses and two for low assessment ratings; duplicates are combined. Match weakness score weights Low=1, Medium=2, High=3 per observation.')
    if match_counts:
        st.caption(f'Match Journal weaknesses found: {len(match_counts)} competencies. Most frequent/important: '+
                   ', '.join(f"{c['competency']} ({match_counts[c['competency_id']]})" for c in match_ranked[:3]))
    else:
        st.caption('No linked Match Journal weaknesses were found for this player. Check that observations are saved as Needs Improvement.')
    if not suggested:st.info('No assessment or match weaknesses recorded. Select competencies manually to start.')
    if focus=='Automatic':
        chosen=proposed
        st.write('**Automatically selected focus:** '+(', '.join(chosen) if chosen else 'None available'))
    else:
        chosen=st.multiselect('Choose training competencies',list(labels),default=proposed if focus=='Assisted' else [],key='planner_focus')
    st.markdown('<div class="tm-player-banner"><strong>3. Suggested Training Session</strong></div>',unsafe_allow_html=True)
    level=profile.get('level','Intermediate')
    warmup=cooldown=5
    available=duration-warmup-cooldown
    st.caption(f'{duration} minutes total: 5 warm-up + {available} development + 5 cool-down.')
    # Build one initial recommendation per selected competency, in priority order.
    def drill_uid(d):
        return (d['Skill Key'],d['Level'],d['Drill ID'])
    def drill_minutes(d):
        try:
            n=float(d['Minutes'])
            return int(n) if n>0 and n.is_integer() else None
        except (ValueError,TypeError):return None
    def matching_drills(label,match_intensity=True):
        c=labels[label]
        key=f"{c['domain']}|{c['competency']}"
        return [d for d in drills if d['Skill Key']==key and d['Level']==level
                and (not match_intensity or d['Intensity'] in ('',intensity)) and drill_minutes(d)]
    original=[]
    for label in chosen:
        candidates=matching_drills(label)
        if candidates:
            d=candidates[0]
            original.append({'key':str(uuid.uuid5(uuid.NAMESPACE_URL,'original:'+label)),
                             'label':label,'uid':drill_uid(d),'minutes':drill_minutes(d),
                             'included':False})
        else:
            original.append({'key':str(uuid.uuid5(uuid.NAMESPACE_URL,'missing:'+label)),
                             'label':label,'uid':None,'minutes':0,'included':False})
    # Apply the 0.9A.2 priority-first allocation to the initial proposal.
    free=available
    for item in original:
        if item['uid'] and item['minutes']<=free:
            item['included']=True
            free-=item['minutes']
    def signature():
        return (tuple(chosen),level,intensity,duration,focus)
    if st.session_state.get('planner_09b_signature')!=signature():
        for widget_key in list(st.session_state):
            if widget_key.startswith(('planner_include_','planner_minutes_','planner_replace_')):
                del st.session_state[widget_key]
        st.session_state.planner_09b_signature=signature()
        st.session_state.planner_09b_items=[dict(x) for x in original]
    items=st.session_state.planner_09b_items
    lookup={drill_uid(d):d for d in drills}
    def show_plan(rows,editable=False):
        allocated=sum(x['minutes'] for x in rows if x['included'] and x['uid'])
        output=[('Warm-up','Standard warm-up','5','5','Scheduled')]
        for x in rows:
            d=lookup.get(x['uid'])
            rec=drill_minutes(d) if d else 0
            alloc=x['minutes'] if x['included'] and d else 0
            status='Scheduled' if alloc else ('No matching drill' if d is None else 'Not Scheduled')
            output.append((x['label'],d['Drill Name'] if d else 'No matching drill available',str(rec) if d else '—',str(alloc),status))
        output.append(('Cool-down','Standard cool-down','5','5','Scheduled'))
        blue_table(['Activity / Competency','Drill','Recommended','Allocated','Status'],output,numeric_columns=(2,3),status_column=4)
        remaining=available-allocated
        st.write(f'**Development allocation:** {allocated} / {available} minutes. '
                 f'**Coverage:** {sum(x["included"] and x["uid"] is not None for x in rows)} of {len(rows)} competencies/drills.')
        if remaining<0:st.error(f'Session exceeds the selected duration by {-remaining} minutes. Remove or shorten drills, or extend the session.')
        elif remaining>0:st.info(f'{remaining} development minutes remain unallocated.')
        excluded=[x for x in rows if x['uid'] and not x['included']]
        if excluded:
            extra=max(0,excluded[0]['minutes']-max(0,remaining))
            total=10+sum(x['minutes'] for x in rows if x['uid'])
            st.caption(f'To include the next recommended drill, extend by {extra} minutes. '
                       f'To include all listed drills at their allocated durations, allow {total} minutes in total.')
        return remaining
    show_plan(original)
    st.markdown('<div class="tm-player-banner"><strong>4. Customise Your Training Plan</strong></div>',unsafe_allow_html=True)
    st.caption('Changes stay in this browser session only. Warm-up and cool-down always remain at five minutes.')
    if st.button('Reset to original recommendations',key='planner_reset'):
        for widget_key in list(st.session_state):
            if widget_key.startswith(('planner_include_','planner_minutes_','planner_replace_')):
                del st.session_state[widget_key]
        st.session_state.planner_09b_items=[dict(x) for x in original]
        st.rerun()
    # Use explicit controls to keep selection, duration and ordering predictable.
    for i,item in enumerate(items):
        d=lookup.get(item['uid'])
        with st.container(border=True):
            st.markdown(f'**{i+1}. {item["label"]}**')
            if d:
                st.caption(f"Recommended: {d['Drill Name']} ({drill_minutes(d)} minutes)")
            else:st.warning('No matching drill currently available.')
            choices=matching_drills(item['label']) if item['label'] in labels else []
            if d and drill_uid(d) not in {drill_uid(x) for x in choices}:choices=[d]+choices
            if choices:
                keys=[drill_uid(x) for x in choices]
                chosen_uid=st.selectbox('Replace drill',keys,index=keys.index(item['uid']) if item['uid'] in keys else 0,
                    format_func=lambda uid:lookup[uid]['Drill Name'],key=f'planner_replace_{item["key"]}')
                if chosen_uid!=item['uid']:
                    item['uid']=chosen_uid
                    item['minutes']=drill_minutes(lookup[chosen_uid])
                    st.rerun()
            c1,c2,c3,c4=st.columns([1,1,1,1])
            include=c1.checkbox('Include',value=item['included'],key=f'planner_include_{item["key"]}')
            minutes=c2.number_input('Minutes',min_value=0,max_value=240,value=int(item['minutes']),step=5,key=f'planner_minutes_{item["key"]}')
            item['included']=include
            item['minutes']=int(minutes)
            if c3.button('Move up',disabled=i==0,key=f'planner_up_{item["key"]}'):
                items[i-1],items[i]=items[i],items[i-1];st.rerun()
            if c4.button('Move down',disabled=i==len(items)-1,key=f'planner_down_{item["key"]}'):
                items[i+1],items[i]=items[i],items[i+1];st.rerun()
            if st.button('Remove drill',key=f'planner_remove_{item["key"]}'):
                items.pop(i);st.rerun()
            if d and item['minutes']!=drill_minutes(d):
                st.caption('Modified duration: the original success measure may need adjusting.')
    st.markdown('**Add another drill**')
    add_level=st.selectbox('Add drill level',[level],key='planner_add_level')
    add_candidates=[d for d in drills if d['Level']==add_level and d['Intensity'] in ('',intensity) and drill_minutes(d)]
    add_candidates.sort(key=lambda d:(d['Domain'],d['Skill'],d['Drill Name']))
    if add_candidates:
        add_keys=list(dict.fromkeys(drill_uid(d) for d in add_candidates))
        add_uid=st.selectbox('Select a drill to add',add_keys,
            format_func=lambda uid:f"{lookup[uid]['Skill']} | {lookup[uid]['Drill Name']} ({drill_minutes(lookup[uid])} min)",key='planner_add_choice')
        if st.button('Add drill to plan',key='planner_add_button'):
            d=lookup[add_uid]
            items.append({'key':str(uuid.uuid4()),'label':f"{d['Domain']} | {d['Skill']}",
                          'uid':add_uid,'minutes':drill_minutes(d),'included':True})
            st.rerun()
    else:st.info('No additional drills match the playing level and intensity.')
    st.markdown('#### Customised session summary')
    show_plan(items,editable=True)
    for i,item in enumerate(items,1):
        d=lookup.get(item['uid'])
        if d:
            with st.expander(f"{i}. {d['Drill Name']} | {item['minutes']} allocated minutes"):
                blue_table(['How to Run the Drill','Success Measure'],[
                    (d['Drill Description'] or 'Not specified',d['Success Measure'] or 'Not specified')])
    st.caption('Preview only: no training plan has been written to Supabase. Editing, saving and completion tracking are planned for later phases.')

else:
    st.title(page)
    st.info('This section is planned for a future version.')

st.divider()
st.caption('TennisMatrix · Version 0.9B.1 · '+('Permanent cloud storage connected' if cloud_ready else 'Temporary test mode'))
