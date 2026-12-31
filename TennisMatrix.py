"""TennisMatrix 0.3.1: home, player profile, compact competency assessment."""
import csv
import uuid
from datetime import date
from pathlib import Path
import streamlit as st

st.set_page_config(page_title="TennisMatrix",page_icon="🎾",layout="wide")
st.markdown("""<style>.block-container{max-width:1100px;padding-top:1.6rem}.hero{background:linear-gradient(110deg,#143e34,#28715d);padding:1.8rem;border-radius:16px;color:white;margin-bottom:1rem}.hero h1{color:white;margin:0}.hero p{color:#e5f5ec;margin:.5rem 0 0}div[data-testid='stForm'] div[data-testid='stVerticalBlock']{gap:.4rem}div[data-testid='stForm'] hr{margin:.25rem 0;border-color:#d7e2dc}</style>""",unsafe_allow_html=True)

@st.cache_data
def load_competencies():
    with (Path(__file__).resolve().parent/'competencies.csv').open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

if 'profile' not in st.session_state:
    st.session_state.profile={'player_id':str(uuid.uuid4()),'name':'','dob':date(2000,1,1),'club':'','coach':'','wtn':'','level':'Intermediate'}
if 'profile_saved' not in st.session_state:st.session_state.profile_saved=False
if 'assessments' not in st.session_state:st.session_state.assessments={}

with st.sidebar:
    st.title('🎾 TennisMatrix')
    page=st.radio('Navigate',['Home','Player Profile','Competency Assessment','Development Dashboard','Match Journal','Training Planner','Drill Library'])
    st.caption('Prototype 0.3.1 · Temporary session storage')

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
    st.warning('Prototype: information is temporary and not saved permanently. Please use test details.')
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
            st.session_state.profile={**p,'name':name.strip(),'dob':dob,'club':club.strip(),'coach':coach.strip(),'wtn':wtn.strip(),'level':level}
            st.session_state.profile_saved=True
            st.success('Profile updated for this session.')
    if st.session_state.profile_saved:
        p=st.session_state.profile
        st.subheader('Profile summary')
        st.write(f'**Player:** {p["name"]}')
        st.write(f'**Playing level:** {p["level"]}')
        st.write(f'**Club:** {p["club"] or "Not entered"}')

elif page=='Competency Assessment':
    st.title('📋 Competency Assessment')
    st.warning('Prototype: ratings are saved only within this session. Use test ratings until permanent storage is added.')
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
        st.session_state.assessments[key]=updated
        ratings=updated
        st.success(f'{domain} ratings saved for this session.')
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
st.caption('TennisMatrix · Prototype 0.3.1 · No permanent data storage')
