import streamlit as st

st.title("📚 YouTube Learning Agent")

topic = st.text_input("Enter Topic")

if st.button("Generate Learning Pack"):

    st.header("🎥 Recommended Videos")

    st.write("1. Kubernetes Crash Course")
    st.write("2. Kubernetes in 1 Hour")
    st.write("3. Kubernetes Hands-On Tutorial")

    st.header("📝 Summary")

    st.write("""
    Kubernetes is a container orchestration platform
    used to deploy, scale and manage applications.
    """)

    st.header("🗺️ Learning Roadmap")

    st.write("""
    Beginner:
    - Containers
    - Docker

    Intermediate:
    - Pods
    - Deployments

    Advanced:
    - Services
    - Ingress
    """)

    st.header("❓ Quiz")

    st.write("Q1: What is a Pod?")