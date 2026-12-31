"""TennisMatrix 0.5: profile, assessments, cloud storage and assessment history."""
import csv
import json
import uuid
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencodea
from urllib.request import Request, urlopen

import pandas as pd
import streamlit as st

st.set_page_config(page_title="TennisMatrix", page_icon="🎾", layout="wide")
st.markdown("""<style>
.block-container{max-width:1100px;padding-top:1.6rem}
.hero{background:linear-gradient(110deg,#143e34,#28715d);padding:1.8rem;border-radius:16px;color:white;margin-bottom:1rem}
.hero h1{color:white;margin:0}.hero p{color:#e5f5ec;margin:.5rem 0 0}
div[data-testid='stForm'] div[data-testid='stVerticalBlock']{gap:.4rem}
div[data-testid='stForm'] hr{margin:.25rem 0;border-color:#d7e2dc}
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
    cfg=cloud_config()
    if not cfg:raise RuntimeError('Cloud storage is not configured.')
    base,key,_=cfg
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
    st.caption('Version 0.5 · Cloud storage' if cloud_ready else 'Version 0.5 · Test mode (temporary)')

if page=='Home':
    st.markdown('<div class="hero"><h1>🎾 TennisMatrix</h1><p>Understand your game. Track your progress. Train with purpose.</p></div>',unsafe_allow_html=True)
    st.write('Welcome to your tennis development hub.')
    st.subheader('Your development tools')
    features=[('👤 Player Profile','Enter your playing details.'),
              ('📋 Competency Assessment','Assess all 42 competencies.'),
              ('🗓️ Assessment History','Review and compare monthly assessments.'),
              ('📈 Development Dashboard','Coming soon.'),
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
            level=st.selectbox('Declared playing level',['Beginner','Intermediate','Advanced'],
                               index=['Beginner','Intermediate','Advanced'].index(p['level']))
        with b:
            coach=st.text_input('Coach (optional)',value=p['coach'],max_chars=100)
            wtn=st.text_input('World Tennis Number (optional)',value=p['wtn'],max_chars=30)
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
        st.write(f'**Player:** {p["name"]}')
        st.write(f'**Playing level:** {p["level"]}')
        st.write(f'**Club:** {p["club"] or "Not entered"}')

elif page=='Competency Assessment':
    st.title('📋 Competency Assessment')
    st.info('Assessments are saved in the cloud.' if cloud_ready else 'Test mode: ratings are temporary.')
    try:competencies=load_competencies()
    except (OSError,UnicodeError):
        st.error('Cannot load competencies.csv. Keep it beside TennisMatrix.py in GitHub.')
        st.stop()
    p=st.session_state.profile
    st.write(f'**Player:** {p["name"] or "Test player"}  |  **Declared level:** {p["level"]}')
    today=date.today()
    months={date(y,m,1) for y in range(today.year-1,today.year+2) for m in range(1,13)}
    months.update(date.fromisoformat(k[1]) for k in st.session_state.assessments if k[0]==p['player_id'])
    months=sorted(months)
    month=st.selectbox('Assessment month',months,index=months.index(date(today.year,today.month,1)),
                       format_func=lambda d:d.strftime('%B %Y'))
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
    for d,v in domain_scores.items():
        count=sum(c['domain']==d and c['competency_id'] in ratings for c in competencies)
        st.write(f'**{d}:** {v:.2f} ({count} rated)' if v is not None else f'**{d}:** Not rated')
    if overall is not None:
        suggested='Beginner' if overall<2.5 else 'Advanced' if overall>4.5 else 'Intermediate'
        st.metric('Overall average of rated domains',f'{overall:.2f}')
        st.write(f'**Provisional suggested level:** {suggested}')
        if total<len(competencies):st.info('Incomplete assessment: overall rating is provisional.')
    else:st.info('Save some ratings to see your assessment summary.')

elif page=='Assessment History':
    st.title('🗓️ Assessment History')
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
            summary.append({'Month':month_label(m),'Competencies rated':count,
                            'Overall average':round(overall,2) if overall is not None else None,
                            'Status':'Complete' if count==len(competencies) else 'Partial'})
        st.subheader('Saved monthly assessments')
        st.dataframe(pd.DataFrame(summary),hide_index=True,use_container_width=True)
        selected_month=st.selectbox('Review month',months,index=len(months)-1,format_func=month_label)
        domain_scores,overall,count=averages(competencies,saved[selected_month])
        st.write(f'**{month_label(selected_month)}:** {count} of {len(competencies)} competencies rated')
        st.dataframe(pd.DataFrame([{'Domain':d,'Average':round(v,2) if v is not None else None}
                                   for d,v in domain_scores.items()]),hide_index=True,use_container_width=True)
        st.subheader('Individual ratings for selected month')
        st.dataframe(pd.DataFrame([{'Domain':c['domain'],'Competency':c['competency'],
            'Rating':saved[selected_month].get(c['competency_id'])} for c in competencies]),
            hide_index=True,use_container_width=True)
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
                    st.metric('Change in overall average',f'{new_overall-old_overall:+.2f}',
                              help='Difference between the average of rated domains in each month.')
                if old_count<42 or new_count<42:
                    st.warning('At least one month is incomplete. Comparisons may reflect different sets of rated competencies.')
                comparison=[]
                for c in competencies:
                    a=saved[earlier].get(c['competency_id'])
                    b=saved[later].get(c['competency_id'])
                    comparison.append({'Domain':c['domain'],'Competency':c['competency'],
                        month_label(earlier):a,month_label(later):b,
                        'Change':b-a if a is not None and b is not None else None})
                st.dataframe(pd.DataFrame(comparison),hide_index=True,use_container_width=True)
                domain_changes=[{'Domain':d,'Earlier':round(old_scores[d],2) if old_scores[d] is not None else None,
                    'Later':round(new_scores[d],2) if new_scores[d] is not None else None,
                    'Change':round(new_scores[d]-old_scores[d],2) if old_scores[d] is not None and new_scores[d] is not None else None}
                    for d in old_scores]
                st.subheader('Domain comparison')
                st.dataframe(pd.DataFrame(domain_changes),hide_index=True,use_container_width=True)
        if len(months)>=2:
            st.subheader('Overall progress over time')
            trend=[]
            for m in months:
                _,score,_=averages(competencies,saved[m])
                if score is not None:trend.append({'Month':pd.to_datetime(m),'Overall average':score})
            if len(trend)>=2:
                chart=pd.DataFrame(trend).set_index('Month')
                st.line_chart(chart,y='Overall average')
            st.caption('Chart includes partial assessments; compare completeness before interpreting trends.')

else:
    st.title(page)
    st.info('This section is planned for a future version.')

st.divider()
st.caption('TennisMatrix · Version 0.5 · '+('Permanent cloud storage connected' if cloud_ready else 'Temporary test mode'))
