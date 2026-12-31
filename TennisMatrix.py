"""TennisMatrix: initial home screen (no personal data stored)."""
import streamlit as st

st.set_page_config(page_title="TennisMatrix | Home", page_icon="🎾", layout="wide")

st.markdown("""<style>
.block-container {max-width: 1100px; padding-top: 2rem;}
.hero {background:linear-gradient(115deg,#123b32,#246957);padding:2rem;border-radius:18px;color:white;margin-bottom:1.5rem}
.hero h1 {color:white;margin:0;font-size:2.6rem}
.hero p {color:#e0f3e9;font-size:1.12rem;margin:0.65rem 0 0}
.section-label {color:#276653;font-weight:700;letter-spacing:.08em;text-transform:uppercase;font-size:.8rem}
.feature {border:1px solid #cbd9d2;border-radius:14px;padding:1.1rem 1.25rem;min-height:155px;margin-bottom:1rem}
.feature h3 {margin:0 0 .5rem;font-size:1.2rem}
.feature p {margin:0;color:inherit;opacity:.85}
</style>""", unsafe_allow_html=True)

st.markdown('<div class="hero"><h1>🎾 TennisMatrix</h1><p>Understand your game. Track your progress. Train with purpose.</p></div>', unsafe_allow_html=True)
st.markdown('**Welcome to your tennis development hub.**')
st.write('TennisMatrix will bring your player profile, skills assessments, match journal and training plans together in one place.')
st.info('Version 0.1: Home screen preview. The sections below are planned features, not active pages yet.', icon='ℹ️')

features = [
    ('👤 Player Profile','Manage your playing level and personal development information.'),
    ('📋 Competency Assessment','Rate your 42 competencies across eight development domains.'),
    ('📈 Development Dashboard','See your strengths, priorities and progress over time.'),
    ('🎾 Match Journal','Record matches and reflect on what went well.'),
    ('⏱️ Training Planner','Build focused sessions, including a 60-minute programme.'),
    ('📚 Drill Library','Explore drills by skill and playing level.'),
]
st.markdown('<p class="section-label">Your development tools</p>', unsafe_allow_html=True)
for i in range(0,len(features),2):
    left,right=st.columns(2, gap='medium')
    for col,(title,description) in zip((left,right),features[i:i+2]):
        with col:
            st.markdown(f'<div class="feature"><h3>{title}</h3><p>{description}</p><p style="margin-top:12px"><small>Coming soon</small></p></div>',unsafe_allow_html=True)

st.divider()
st.caption('TennisMatrix · Prototype 0.1 · No player data is collected or saved in this version.')
