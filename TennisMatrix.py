"""TennisMatrix 0.3.1: home, player profile, compact competency assessment."""
import csv
import uuid
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from datetime import date
from pathlib import Path
import streamlit as st

st.set_page_config(page_title="TennisMatrix",page_icon="🎾",layout="wide")

# Single-player prototype: keep this Streamlit app PRIVATE.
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
        with urlopen(Request(url,data=payload,headers=headers,method=method),timeout=15) as resp:
            content=resp.read().decode('utf-8')
            return json.loads(content) if content else []
    except HTTPError as exc:
        raise RuntimeError(f'Database returned HTTP {exc.code}. Check your Supabase tables and Streamlit Secrets.') from exc
    except URLError as exc:
        raise RuntimeError('Could not reach the database. Check its project URL and connection.') from exc

def load_cloud():
    cfg=cloud_config()
    if not cfg:return
    player_id=cfg[2]
    profiles=cloud_request('tm_profiles',params={'select':'*','id':f'eq.{player_id}'})
    if profiles:
        r=profiles[0]
        st.session_state.profile={'player_id':player_id,'name':r['name'],'dob':date.fromisoformat(r['dob']) if r.get('dob') else date(2000,1,1),'club':r.get('club') or '', 'coach':r.get('coach') or '', 'wtn':r.get('wtn') or '', 'level':r['level']}
        st.session_state.profile_saved=True
    else:st.session_state.profile['player_id']=player_id
    rows=cloud_request('tm_assessments',params={'select':'month,ratings','player_id':f'eq.{player_id}'})
    st.session_state.assessments={(player_id,r['month']):{k:int(v) for k,v in r['ratings'].items()} for r in rows}

def save_profile(p):
    cloud_request('tm_profiles','POST',params={'on_conflict':'id'},body={'id':p['player_id'],'name':p['name'],'dob':p['dob'].isoformat(),'club':p['club'],'coach':p['coach'],'wtn':p['wtn'],'level':p['level']})

def save_assessment(player_id,month,ratings):
    cloud_request('tm_assessments','POST',params={'on_conflict':'player_id,month'},body={'player_id':player_id,'month':month,'ratings':ratings})

st.markdown("""<style>.block-container{max-width:1100px;padding-top:1.6rem}.hero{background:linear-gradient(110deg,#143e34,#28715d);padding:1.8rem;border-radius:16px;color:white;margin-bottom:1rem}.hero h1{color:white;margin:0}.hero p{color:#e5f5ec;margin:.5rem 0 0}div[data-testid='stForm'] div[data-testid='stVerticalBlock']{gap:.4rem}div[data-testid='stForm'] hr{margin:.25rem 0;border-color:#d7e2dc}</style>""",unsafe_allow_html=True)

@st.cache_data
def load_competencies():
    with (Path(__file__).resolve().parent/'competencies.csv').open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

if 'profile' not in st.session_state:
    st.session_state.profile={'player_id':str(uuid.uuid4()),'name':'','dob':date(2000,1,1),'club':'','coach':'','wtn':'','level':'Intermediate'}
if 'profile_saved' not in st.session_state:st.session_state.profile_saved=False
if 'assessments' not in st.session_state:st.session_state.assessments={}
if 'cloud_loaded' not in st.session_state:
    st.session_state.cloud_loaded=False
    if cloud_config():
        try:
            load_cloud()
            st.session_state.cloud_loaded=True
        except RuntimeError as exc:st.session_state.cloud_error=str(exc)

cloud_ready=bool(cloud_config() and st.session_state.cloud_loaded)
if cloud_config() and not cloud_ready:
    st.error('Cloud connection failed: '+st.session_state.get('cloud_error','Restart the app to retry.'))
    st.stop()


with st.sidebar:
    st.title('🎾 TennisMatrix')
    page=st.radio('Navigate',['Home','Player Profile','Competency Assessment','Development Dashboard','Match Journal','Training Planner','Drill Library'])
    st.caption('Version 0.4 · Cloud storage' if cloud_ready else 'Version 0.4 · Test mode (not permanent)')

if page=='Home':
    st.markdown('<div class="hero"><h1>🎾 TennisMatrix</h1><p>Understand your game. Track your progress. Train with purpose.</p></div>',unsafe_allow_html=True)
    st.write('Welcome to your tennis development hub.')
    st.subheader('Your development tools')
    features=[('👤 Player Profile','Enter your playing details.'),('📋 Competency Assessment','Assess all 42 competencies.'),('📈 Development Dashboard','Coming soon.'),('🎾 Match Journal','Coming soon.'),('⏱️ Training Planner','Coming soon.'),('📚 Drill Library','Coming soon.')]
    for i in range(0,len(features),2):
        cols=st.columns(2)
        for col,(title,desc) in zip(cols,features[i:i+2]):
            with col:
                with st.container(border=True):
                    st.subheader(title)
                    st.write(desc)

elif page=='Player Profile':
    st.title('👤 Player Profile')
    st.info('Cloud storage is connected.' if cloud_ready else 'Test mode only: permanent storage is not configured. Do not enter real personal information.')
    p=st.session_state.profile
    with st.form('profile_form'):
        name=st.text_input('Player name',value=p['name'],max_chars=100)
        a,b=st.columns(2)
        with a:
            dob=st.date_input('Date of birth',value=p['dob'],min_value=date(1900,1,1),max_value=date.today())
            club=st.text_input('Club',value=p['club'],max_chars=100)
            level=st.selectbox('Declared playing level',['Beginner','Intermediate','Advanced'],index=['Beginner','Intermediate','Advanced'].index(p['level']))
        with b:
            coach=st.text_input('Coach (optional)',value=p['coach'],max_chars=100)
            wtn=st.text_input('World Tennis Number (optional)',value=p['wtn'],max_chars=30)
        submitted=st.form_submit_button('Save profile for this session',type='primary')
    if submitted:
        if not name.strip():st.error('Please enter a player name.')
        else:
            updated={**p,'name':name.strip(),'dob':dob,'club':club.strip(),'coach':coach.strip(),'wtn':wtn.strip(),'level':level}
            if cloud_ready:
                try:save_profile(updated)
                except RuntimeError as exc:st.error(f'Profile NOT saved: {exc}')
                else:
                    st.session_state.profile=updated
                    st.session_state.profile_saved=True
                    st.success('Profile saved permanently.')
            else:
                st.session_state.profile=updated
                st.session_state.profile_saved=True
                st.success('Profile saved for this session only.')
    if st.session_state.profile_saved:
        p=st.session_state.profile
        st.subheader('Profile summary')
        st.write(f'**Player:** {p["name"]}')
        st.write(f'**Playing level:** {p["level"]}')
        st.write(f'**Club:** {p["club"] or "Not entered"}')

elif page=='Competency Assessment':
    st.title('📋 Competency Assessment')
    st.info('Assessments are saved in the cloud.' if cloud_ready else 'Test mode: ratings are temporary. Do not enter real personal information.')
    try:competencies=load_competencies()
    except (OSError,UnicodeError):
        st.error('Cannot load competencies.csv. Upload it beside TennisMatrix.py in GitHub.')
        st.stop()
    p=st.session_state.profile
    st.write(f'**Player:** {p["name"] or "Test player"}  |  **Declared level:** {p["level"]}')
    today=date.today()
    months=[date(y,m,1) for y in range(today.year-1,today.year+2) for m in range(1,13)]
    month=st.selectbox('Assessment month',months,index=months.index(date(today.year,today.month,1)),format_func=lambda d:d.strftime('%B %Y'))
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
                else:
                    st.markdown('**Progression Target:** Competency Achieved')
            with rating_col:
                current=ratings.get(c['competency_id'])
                selected[c['competency_id']]=st.selectbox('Self-rating',labels,index=current if current is not None else 0,key=f'r_{month}_{c["competency_id"]}')
            st.divider()
        save=st.form_submit_button('Save this domain for this session',type='primary')
    if save:
        updated=dict(ratings)
        for cid,label in selected.items():
            if label=='Not rated':updated.pop(cid,None)
            else:updated[cid]=int(label[0])
        if cloud_ready and not st.session_state.profile_saved:
            st.error('Save your Player Profile before saving an assessment.')
        elif cloud_ready:
            try:save_assessment(p['player_id'],month.isoformat(),updated)
            except RuntimeError as exc:st.error(f'Ratings NOT saved: {exc}')
            else:
                st.session_state.assessments[key]=updated
                ratings=updated
                st.success(f'{domain} ratings saved permanently for {month:%B %Y}.')
        else:
            st.session_state.assessments[key]=updated
            ratings=updated
            st.success(f'{domain} ratings saved for this session only.')
    st.subheader('Assessment summary')
    total=sum(c['competency_id'] in ratings for c in competencies)
    st.progress(total/len(competencies),text=f'{total} of {len(competencies)} competencies rated')
    scores=[]
    for d in domains:
        values=[ratings[c['competency_id']] for c in competencies if c['domain']==d and c['competency_id'] in ratings]
        avg=sum(values)/len(values) if values else None
        if avg is not None:scores.append(avg)
        st.write(f'**{d}:** {avg:.2f} ({len(values)} rated)' if avg is not None else f'**{d}:** Not rated')
    if scores:
        overall=sum(scores)/len(scores)
        suggested='Beginner' if overall<2.5 else 'Advanced' if overall>4.5 else 'Intermediate'
        st.metric('Overall average of rated domains',f'{overall:.2f}')
        st.write(f'**Provisional suggested level:** {suggested}')
        if total<42:st.info('Some ratings are missing. The overall result is provisional until all 42 are rated.')
    else:st.info('Save some ratings to see your assessment summary.')
else:
    st.title(page)
    st.info('This section is planned for a future version.')

st.divider()
if cloud_config() and not cloud_ready:
    st.error('Cloud storage is configured but unavailable: '+st.session_state.get('cloud_error','Please reload the app.'))
st.caption('TennisMatrix · Version 0.4 · '+('Permanent cloud storage connected' if cloud_ready else 'Temporary test mode'))
