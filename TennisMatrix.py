"""TennisMatrix prototype 0.2: Home and Player Profile."""
from datetime import date
import uuid
import streamlit as st

st.set_page_config(page_title="TennisMatrix", page_icon="🎾", layout="wide")
st.markdown("""<style>
.block-container{max-width:1050px;padding-top:1.7rem}
.hero{background:linear-gradient(110deg,#143e34,#28715d);padding:1.8rem;border-radius:16px;color:white;margin-bottom:1rem}
.hero h1{color:white;margin:0}.hero p{color:#e5f5ec;margin:.5rem 0 0}
</style>""",unsafe_allow_html=True)

if "profile" not in st.session_state:
    st.session_state.profile = {"player_id":str(uuid.uuid4()),"name":"","dob":date(2000,1,1),"club":"","coach":"","wtn":"","level":"Intermediate"}
if "profile_saved" not in st.session_state:
    st.session_state.profile_saved = False

with st.sidebar:
    st.title("🎾 TennisMatrix")
    page = st.radio("Navigate",["Home","Player Profile","Competency Assessment","Development Dashboard","Match Journal","Training Planner","Drill Library"])
    st.caption("Prototype 0.2")

if page == "Home":
    st.markdown('<div class="hero"><h1>🎾 TennisMatrix</h1><p>Understand your game. Track your progress. Train with purpose.</p></div>',unsafe_allow_html=True)
    st.write("Welcome to your tennis development hub.")
    st.subheader("Your development tools")
    features=[("👤 Player Profile","Enter your playing details. Available now."),("📋 Competency Assessment","Rate your 42 competencies. Coming next."),("📈 Development Dashboard","Review your progress. Coming soon."),("🎾 Match Journal","Reflect on your matches. Coming soon."),("⏱️ Training Planner","Plan your 60-minute sessions. Coming soon."),("📚 Drill Library","Find suitable drills. Coming soon.")]
    for i in range(0,len(features),2):
        cols=st.columns(2)
        for col,(title,desc) in zip(cols,features[i:i+2]):
            with col:
                with st.container(border=True):
                    st.subheader(title)
                    st.write(desc)
    if st.session_state.profile_saved:
        st.success("Player profile entered for this session.")

elif page == "Player Profile":
    st.title("👤 Player Profile")
    st.write("Enter your details below. These will later connect to your assessments and training plans.")
    st.warning("Prototype only: details are held temporarily in this browser session, not saved to a database. Avoid entering sensitive information until secure storage is added.")
    p=st.session_state.profile
    with st.form("profile_form"):
        name=st.text_input("Player name",value=p["name"],max_chars=100)
        a,b=st.columns(2)
        with a:
            dob=st.date_input("Date of birth",value=p["dob"],min_value=date(1900,1,1),max_value=date.today())
            club=st.text_input("Club",value=p["club"],max_chars=100)
            level=st.selectbox("Declared playing level",["Beginner","Intermediate","Advanced"],index=["Beginner","Intermediate","Advanced"].index(p["level"]))
        with b:
            coach=st.text_input("Coach (optional)",value=p["coach"],max_chars=100)
            wtn=st.text_input("World Tennis Number (optional)",value=p["wtn"],max_chars=30)
        submitted=st.form_submit_button("Save profile for this session",type="primary")
    if submitted:
        if not name.strip():
            st.error("Please enter a player name.")
        else:
            st.session_state.profile={**p,"name":name.strip(),"dob":dob,"club":club.strip(),"coach":coach.strip(),"wtn":wtn.strip(),"level":level}
            st.session_state.profile_saved=True
            st.success("Profile updated for this session.")
    if st.session_state.profile_saved:
        saved=st.session_state.profile
        st.subheader("Profile summary")
        st.write(f'**Player:** {saved["name"]}')
        st.write(f'**Playing level:** {saved["level"]}')
        st.write(f'**Club:** {saved["club"] or "Not entered"}')
        st.caption("A permanent internal Player ID has been assigned for this session. It will be stored securely when we add the database.")
else:
    st.title(page)
    st.info("This section is planned. We'll build it after Player Profile.")

st.divider()
st.caption("TennisMatrix · Prototype 0.2 · Session-only data; no permanent storage yet")
