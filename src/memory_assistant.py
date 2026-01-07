import streamlit as st
import sqlite3
import json
import datetime
import uuid
import re
import pandas as pd
from typing import List, Dict, Any
from dataclasses import dataclass

try:
    from audio_recorder_streamlit import audio_recorder
    import speech_recognition as sr
    VOICE_AVAILABLE = True
except ImportError:
    VOICE_AVAILABLE = False

@dataclass
class Memory:
    id: str
    content: str
    timestamp: str
    importance: float
    memory_type: str

class AIMemoryAssistant:
    def __init__(self):
        self.db_path = "ai_memories.db"
        self._init_db()
    
    def _init_db(self):
        """Initialize database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                importance REAL DEFAULT 0.5,
                memory_type TEXT DEFAULT 'general'
            )
        ''')
        conn.commit()
        conn.close()
    
    def classify_intent(self, text: str) -> str:
        """Classify user intent"""
        text_lower = text.lower()
        if any(word in text_lower for word in ["find", "search", "what", "when", "show", "get"]):
            return "retrieve"
        elif any(word in text_lower for word in ["hi", "hello", "help", "how"]):
            return "help"
        else:
            return "store"
    
    def calculate_importance(self, content: str) -> float:
        """Calculate memory importance"""
        score = 0.5
        important_words = ['important', 'urgent', 'deadline', 'meeting', 'appointment', 'critical']
        if any(word in content.lower() for word in important_words):
            score += 0.3
        if len(content) > 100:
            score += 0.2
        return min(score, 1.0)
    
    def classify_memory_type(self, content: str) -> str:
        """Classify memory type"""
        content_lower = content.lower()
        if any(word in content_lower for word in ['meeting', 'appointment', 'call']):
            return 'event'
        elif any(word in content_lower for word in ['task', 'todo', 'do']):
            return 'task'
        elif any(word in content_lower for word in ['idea', 'thought']):
            return 'idea'
        else:
            return 'general'
    
    def store_memory(self, content: str, memory_type: str = None, reminder_time: str = None) -> str:
        """Store a memory with optional reminder"""
        memory_id = str(uuid.uuid4())
        importance = self.calculate_importance(content)
        if memory_type is None:
            memory_type = self.classify_memory_type(content)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Add reminder_time column if it doesn't exist
        cursor.execute("PRAGMA table_info(memories)")
        columns = [column[1] for column in cursor.fetchall()]
        if 'reminder_time' not in columns:
            cursor.execute('ALTER TABLE memories ADD COLUMN reminder_time TEXT')
        
        cursor.execute('''
            INSERT INTO memories (id, content, timestamp, importance, memory_type, reminder_time)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            memory_id,
            content,
            datetime.datetime.now().isoformat(),
            importance,
            memory_type,
            reminder_time
        ))
        conn.commit()
        conn.close()
        return memory_id
    
    def retrieve_memories(self, query: str, limit: int = 5) -> List[Dict]:
        """Retrieve memories"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM memories')
        all_memories = cursor.fetchall()
        conn.close()
        
        query_words = set(query.lower().split())
        scored_memories = []
        
        for memory in all_memories:
            content_words = set(memory[1].lower().split())
            intersection = len(query_words.intersection(content_words))
            union = len(query_words.union(content_words))
            similarity = intersection / union if union > 0 else 0
            
            if similarity > 0 or query.lower() in memory[1].lower():
                scored_memories.append({
                    "id": memory[0],
                    "content": memory[1],
                    "timestamp": memory[2],
                    "importance": memory[3],
                    "memory_type": memory[4],
                    "similarity": similarity
                })
        
        scored_memories.sort(key=lambda x: x['similarity'], reverse=True)
        return scored_memories[:limit]
    
    def get_memory_count(self) -> int:
        """Get total memory count"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM memories')
        count = cursor.fetchone()[0]
        conn.close()
        return count
    
    def clear_all_memories(self) -> bool:
        """Clear all memories"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('DELETE FROM memories')
            rows_affected = cursor.rowcount
            conn.commit()
            conn.close()
            
            # VACUUM must be run outside transaction
            if rows_affected > 0:
                conn = sqlite3.connect(self.db_path)
                conn.execute('VACUUM')
                conn.close()
            
            return rows_affected > 0
        except Exception as e:
            return False
    
    def get_memory_stats(self) -> Dict:
        """Get memory statistics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Get type counts
        cursor.execute('SELECT memory_type, COUNT(*) FROM memories GROUP BY memory_type')
        type_counts = dict(cursor.fetchall())
        
        # Get importance stats
        cursor.execute('SELECT AVG(importance), MIN(importance), MAX(importance) FROM memories')
        importance_stats = cursor.fetchone()
        
        conn.close()
        
        return {
            'type_counts': type_counts,
            'avg_importance': importance_stats[0] or 0,
            'min_importance': importance_stats[1] or 0,
            'max_importance': importance_stats[2] or 0
        }
    
    def get_due_reminders(self) -> List[Dict]:
        """Get reminders that are due"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Add reminder_time column if it doesn't exist
        cursor.execute("PRAGMA table_info(memories)")
        columns = [column[1] for column in cursor.fetchall()]
        if 'reminder_time' not in columns:
            cursor.execute('ALTER TABLE memories ADD COLUMN reminder_time TEXT')
            conn.commit()
        
        now = datetime.datetime.now().isoformat()
        cursor.execute('''
            SELECT id, content, reminder_time, memory_type 
            FROM memories 
            WHERE reminder_time IS NOT NULL AND reminder_time <= ?
        ''', (now,))
        
        reminders = []
        for row in cursor.fetchall():
            reminders.append({
                'id': row[0],
                'content': row[1],
                'reminder_time': row[2],
                'memory_type': row[3]
            })
        
        conn.close()
        return reminders
    
    def delete_memory(self, memory_id: str) -> bool:
        """Delete a specific memory"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # First check if the memory exists
            cursor.execute('SELECT COUNT(*) FROM memories WHERE id = ?', (memory_id,))
            exists = cursor.fetchone()[0] > 0
            
            if not exists:
                conn.close()
                return False
            
            # Delete the memory
            cursor.execute('DELETE FROM memories WHERE id = ?', (memory_id,))
            rows_affected = cursor.rowcount
            conn.commit()
            conn.close()
            return rows_affected > 0
        except Exception as e:
            print(f"Delete error: {e}")
            return False

def main():
    st.set_page_config(
        page_title="AI Personal Memory Assistant",
        page_icon="🧠",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # Custom CSS for better UI
    st.markdown("""
    <style>
    .main-header {
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        padding: 1rem;
        border-radius: 10px;
        color: white;
        text-align: center;
        margin-bottom: 2rem;
    }
    .metric-card {
        background: #f8f9fa;
        padding: 1rem;
        border-radius: 8px;
        border-left: 4px solid #667eea;
        margin: 0.5rem 0;
    }
    .memory-card {
        background: white;
        padding: 1rem;
        border-radius: 8px;
        border: 1px solid #e9ecef;
        margin: 0.5rem 0;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        color: #495057;
    }
    .success-message {
        background: #d4edda;
        color: #155724;
        padding: 0.75rem;
        border-radius: 5px;
        border: 1px solid #c3e6cb;
    }
    .warning-message {
        background: #fff3cd;
        color: #856404;
        padding: 0.75rem;
        border-radius: 5px;
        border: 1px solid #ffeaa7;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        height: 50px;
        padding-left: 20px;
        padding-right: 20px;
        background-color: #f8f9fa;
        border-radius: 8px 8px 0 0;
        color: #495057;
    }
    .stTabs [aria-selected="true"] {
        background-color: #667eea;
        color: white;
    }
    </style>
    """, unsafe_allow_html=True)
    
    # Initialize assistant
    if 'assistant' not in st.session_state:
        st.session_state.assistant = AIMemoryAssistant()
    
    if 'chat_history' not in st.session_state:
        st.session_state.chat_history = []
    
    # Sidebar with improved styling
    with st.sidebar:
        st.markdown("""
        <div style="text-align: center; padding: 1rem; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); border-radius: 10px; margin-bottom: 1rem;">
            <h1 style="color: white; margin: 0;">🧠 AI Memory</h1>
            <h3 style="color: white; margin: 0; font-weight: 300;">Assistant</h3>
        </div>
        """, unsafe_allow_html=True)
        
        # Memory count with styling
        memory_count = st.session_state.assistant.get_memory_count()
        col1, col2 = st.columns(2)
        with col1:
            st.metric("📚 Memories", memory_count)
        with col2:
            if st.button("🔄", help="Refresh"):
                st.rerun()
        
        st.markdown("---")
        
        # Memory stats with better presentation
        stats = st.session_state.assistant.get_memory_stats()
        st.markdown("### 📊 Memory Overview")
        
        if stats['type_counts']:
            for mem_type, count in stats['type_counts'].items():
                icon = {"event": "📅", "task": "✅", "idea": "💡", "general": "📝"}.get(mem_type, "📄")
                st.markdown(f"{icon} **{mem_type.title()}:** {count}")
            
            if stats['avg_importance'] > 0:
                st.markdown("---")
                st.metric("⭐ Avg Importance", f"{stats['avg_importance']:.1f}")
        else:
            st.info("No memories yet!")
    
    # Main interface with improved header
    st.markdown("""
    <div class="main-header">
        <h1>🧠 AI-Powered Personal Memory Assistant</h1>
        <p style="margin: 0; opacity: 0.9;">Your intelligent companion for contextual memory management and cognitive enhancement</p>
    </div>
    """, unsafe_allow_html=True)
    
    # Tabs
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["💬 Chat", "🔍 Search", "📊 Analytics", "🔔 Reminders", "🗑️ Delete", "⚙️ Settings"])
    
    with tab1:
        st.subheader("Natural Language Interface")
        
        # Check for due reminders with better styling
        due_reminders = st.session_state.assistant.get_due_reminders()
        if due_reminders:
            st.markdown("""
            <div style="background: #f8d7da; color: #721c24; padding: 1rem; border-radius: 8px; border-left: 4px solid #dc3545; margin-bottom: 1rem;">
                <h4>🔔 {} Reminder(s) Due!</h4>
            </div>
            """.format(len(due_reminders)), unsafe_allow_html=True)
            
            for reminder in due_reminders:
                st.markdown("""
                <div style="background: #fff3cd; color: #856404; padding: 0.75rem; border-radius: 5px; margin: 0.5rem 0; border-left: 3px solid #ffc107;">
                    ⏰ <strong>{}:</strong> {}
                </div>
                """.format(reminder['memory_type'].title(), reminder['content']), unsafe_allow_html=True)
        
        # Text input
        user_input = st.text_input(
            "Tell me something or ask me to remember:",
            placeholder="Remember that I have a meeting with John tomorrow at 3 PM"
        )
        
        # Memory type and reminder selection with better layout
        st.markdown("### 🎯 Memory Configuration")
        col1, col2, col3 = st.columns([2, 1, 2])
        
        with col1:
            memory_type = st.selectbox(
                "📝 Memory Type:",
                options=["event", "task", "idea", "general"],
                index=3,
                help="Select the type of memory you're storing",
                format_func=lambda x: {'event': '📅 Event', 'task': '✅ Task', 'idea': '💡 Idea', 'general': '📄 General'}[x]
            )
        
        with col2:
            set_reminder = st.checkbox("⏰ Set Reminder")
        
        with col3:
            reminder_time = None
            if set_reminder:
                reminder_date = st.date_input("📅 Date", datetime.date.today())
                reminder_time_input = st.time_input("🕐 Time", datetime.time(9, 0))
                reminder_time = datetime.datetime.combine(reminder_date, reminder_time_input).isoformat()
        
        # Voice input
        if VOICE_AVAILABLE:
            st.markdown("**🎤 Voice Input:**")
            audio_bytes = audio_recorder(
                text="Click to record",
                recording_color="#e74c3c",
                neutral_color="#6aa36f"
            )
            
            if audio_bytes:
                if 'last_audio' not in st.session_state:
                    st.session_state.last_audio = None
                
                if st.session_state.last_audio != audio_bytes:
                    st.session_state.last_audio = audio_bytes
                    
                    with st.spinner('Processing voice...'):
                        try:
                            with open("temp_audio.wav", "wb") as f:
                                f.write(audio_bytes)
                            
                            r = sr.Recognizer()
                            with sr.AudioFile("temp_audio.wav") as source:
                                audio = r.record(source)
                                voice_text = r.recognize_google(audio)
                            
                            st.success(f"✅ Voice: {voice_text}")
                            
                            # Auto-process voice
                            intent = st.session_state.assistant.classify_intent(voice_text)
                            
                            if intent == "store":
                                memory_id = st.session_state.assistant.store_memory(voice_text, memory_type, reminder_time)
                                response = f"✅ Memory stored as {memory_type}! (ID: {memory_id[:8]}...)"
                                if reminder_time:
                                    response += f" Reminder set for {reminder_time[:16]}"
                            elif intent == "retrieve":
                                memories = st.session_state.assistant.retrieve_memories(voice_text)
                                if memories:
                                    response = f"🔍 Found {len(memories)} memories:\n"
                                    for mem in memories[:2]:
                                        response += f"• {mem['content'][:60]}...\n"
                                else:
                                    response = "❌ No memories found."
                            else:
                                response = "👋 Hello! I can help you store and retrieve memories."
                            
                            st.session_state.chat_history.append({
                                "user": voice_text,
                                "assistant": response,
                                "timestamp": datetime.datetime.now()
                            })
                            
                            import os
                            if os.path.exists("temp_audio.wav"):
                                os.remove("temp_audio.wav")
                                
                        except Exception as e:
                            st.error(f"Voice recognition failed: {str(e)}")
        else:
            st.info("🎤 Voice input not available. Install: pip install audio-recorder-streamlit SpeechRecognition")
        
        # Process text input
        if st.button("Process Text", type="primary") and user_input:
            intent = st.session_state.assistant.classify_intent(user_input)
            
            if intent == "store":
                memory_id = st.session_state.assistant.store_memory(user_input, memory_type, reminder_time)
                response = f"✅ Memory stored as {memory_type}! (ID: {memory_id[:8]}...)"
                if reminder_time:
                    response += f" Reminder set for {reminder_time[:16]}"
            elif intent == "retrieve":
                memories = st.session_state.assistant.retrieve_memories(user_input)
                if memories:
                    response = f"🔍 Found {len(memories)} relevant memories:\n"
                    for mem in memories[:3]:
                        response += f"• {mem['content'][:80]}...\n"
                else:
                    response = "❌ No relevant memories found."
            else:
                response = "👋 Hello! I can help you store and retrieve memories."
            
            st.session_state.chat_history.append({
                "user": user_input,
                "assistant": response,
                "timestamp": datetime.datetime.now()
            })
        
        # Chat history
        st.markdown("### Conversation History")
        if st.session_state.chat_history:
            for chat in reversed(st.session_state.chat_history[-10:]):
                with st.container():
                    st.markdown(f"**You:** {chat['user']}")
                    st.markdown(f"**Assistant:** {chat['assistant']}")
                    st.caption(f"_{chat['timestamp'].strftime('%H:%M:%S')}_")
                    st.markdown("---")
        else:
            st.info("No conversation history yet. Start by saying something!")
    
    with tab2:
        st.subheader("Memory Search & Retrieval")
        
        search_query = st.text_input("Search your memories:", placeholder="meetings with John")
        search_limit = st.slider("Number of results", 1, 20, 5)
        
        col1, col2 = st.columns(2)
        with col1:
            search_clicked = st.button("🔍 Search")
        with col2:
            view_all_clicked = st.button("📋 View All Memories")
        
        memories = []
        if search_clicked and search_query:
            memories = st.session_state.assistant.retrieve_memories(search_query, search_limit)
        elif view_all_clicked:
            # Get all memories with proper column handling
            conn = sqlite3.connect(st.session_state.assistant.db_path)
            cursor = conn.cursor()
            
            # Check table structure first
            cursor.execute("PRAGMA table_info(memories)")
            columns = [column[1] for column in cursor.fetchall()]
            
            cursor.execute('SELECT id, content, timestamp, importance, memory_type FROM memories ORDER BY timestamp DESC LIMIT ?', (search_limit,))
            all_memories = cursor.fetchall()
            conn.close()
            
            for memory in all_memories:
                memories.append({
                    "id": memory[0],
                    "content": memory[1],
                    "timestamp": memory[2],
                    "importance": memory[3],
                    "memory_type": memory[4],
                    "similarity": 1.0
                })
            
        if memories:
            st.markdown(f"### 🔍 Found {len(memories)} memories")
            for i, memory in enumerate(memories):
                icon = {"event": "📅", "task": "✅", "idea": "💡", "general": "📄"}.get(memory['memory_type'], "📄")
                
                st.markdown("""
                <div class="memory-card">
                    <div style="display: flex; align-items: center; margin-bottom: 0.5rem;">
                        <span style="font-size: 1.2em; margin-right: 0.5rem;">{}</span>
                        <strong>{}. {}</strong>
                    </div>
                    <div style="color: #6c757d; font-size: 0.9em;">
                        {} | ⭐ {:.1f} | 🕐 {}
                    </div>
                </div>
                """.format(
                    icon, i+1, memory['content'][:100] + ("..." if len(memory['content']) > 100 else ""),
                    memory['memory_type'].title(), memory['importance'], memory['timestamp'][:16]
                ), unsafe_allow_html=True)
        elif search_clicked or view_all_clicked:
            st.warning("No memories found.")
        else:
            st.info("Click 'Search' to find specific memories or 'View All Memories' to see all stored memories with delete options.")
    
    with tab3:
        st.subheader("Memory Analytics")
        
        stats = st.session_state.assistant.get_memory_stats()
        
        if stats['type_counts']:
            col1, col2 = st.columns(2)
            
            with col1:
                st.markdown("#### Memory Types Distribution")
                for mem_type, count in stats['type_counts'].items():
                    st.write(f"**{mem_type.title()}:** {count}")
            
            with col2:
                st.markdown("#### Importance Statistics")
                st.metric("Average Importance", f"{stats['avg_importance']:.2f}")
                st.metric("Min Importance", f"{stats['min_importance']:.2f}")
                st.metric("Max Importance", f"{stats['max_importance']:.2f}")
            
            # Recent memories
            st.markdown("#### Recent Memories")
            recent_memories = st.session_state.assistant.retrieve_memories("", 5)
            for memory in recent_memories:
                st.write(f"• **{memory['memory_type'].title()}:** {memory['content'][:100]}...")
        else:
            st.info("No memories to analyze yet. Start by adding some memories!")
    
    with tab4:
        st.subheader("Reminders & Notifications")
        
        # Show all upcoming reminders
        conn = sqlite3.connect(st.session_state.assistant.db_path)
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(memories)")
        columns = [column[1] for column in cursor.fetchall()]
        if 'reminder_time' in columns:
            cursor.execute('''
                SELECT id, content, reminder_time, memory_type 
                FROM memories 
                WHERE reminder_time IS NOT NULL 
                ORDER BY reminder_time
            ''')
            all_reminders = cursor.fetchall()
        else:
            all_reminders = []
        conn.close()
        
        if all_reminders:
            st.markdown("### ⏰ Upcoming Reminders")
            for reminder in all_reminders:
                reminder_dt = datetime.datetime.fromisoformat(reminder[2])
                is_due = reminder_dt <= datetime.datetime.now()
                
                status_color = "#dc3545" if is_due else "#28a745"
                status_text = "🔴 DUE" if is_due else "🟢 UPCOMING"
                icon = {"event": "📅", "task": "✅", "idea": "💡", "general": "📄"}.get(reminder[3], "📄")
                
                col1, col2 = st.columns([4, 1])
                with col1:
                    st.markdown("""
                    <div style="background: white; padding: 1rem; border-radius: 8px; border-left: 4px solid {}; margin: 0.5rem 0; color: #495057;">
                        <div style="color: {}; font-weight: bold; margin-bottom: 0.5rem;">{}</div>
                        <div>{} <strong>{}:</strong> {}</div>
                        <div style="color: #6c757d; font-size: 0.9em; margin-top: 0.5rem;">📅 {}</div>
                    </div>
                    """.format(
                        status_color, status_color, status_text, icon, reminder[3].title(), 
                        reminder[1][:60] + ("..." if len(reminder[1]) > 60 else ""),
                        reminder_dt.strftime('%Y-%m-%d %H:%M')
                    ), unsafe_allow_html=True)
                
                with col2:
                    if st.button("🗑️ Remove", key=f"rem_{reminder[0]}", help="Remove reminder"):
                        conn = sqlite3.connect(st.session_state.assistant.db_path)
                        cursor = conn.cursor()
                        cursor.execute('UPDATE memories SET reminder_time = NULL WHERE id = ?', (reminder[0],))
                        conn.commit()
                        conn.close()
                        st.success("✅ Reminder removed!")
                        st.rerun()
        else:
            st.info("No reminders set. Add reminders when storing memories!")
    
    with tab5:
        st.subheader("Delete Individual Memories")
        
        # Get all memories for deletion
        conn = sqlite3.connect(st.session_state.assistant.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT id, content, timestamp, memory_type FROM memories ORDER BY timestamp DESC')
        all_memories = cursor.fetchall()
        conn.close()
        
        if all_memories:
            st.markdown(f"### 📚 Total memories: {len(all_memories)}")
            
            # Create options for selectbox with better formatting
            memory_options = {}
            for i, memory in enumerate(all_memories):
                icon = {"event": "📅", "task": "✅", "idea": "💡", "general": "📄"}.get(memory[3], "📄")
                display_text = f"{icon} {i+1}. {memory[1][:50]}... ({memory[3]}) - {memory[2][:16]}"
                memory_options[display_text] = memory[0]
            
            # Select memory to delete with better styling
            st.markdown("#### 🎯 Select Memory to Delete")
            selected_memory = st.selectbox(
                "Choose from your memories:",
                options=list(memory_options.keys()),
                index=0,
                label_visibility="collapsed"
            )
            
            if selected_memory:
                memory_id = memory_options[selected_memory]
                selected_mem = next(mem for mem in all_memories if mem[0] == memory_id)
                
                # Show selected memory with better styling
                st.markdown("""
                <div style="background: #e3f2fd; padding: 1rem; border-radius: 8px; border-left: 4px solid #2196f3; margin: 1rem 0; color: #495057;">
                    <h5 style="color: #495057;">📋 Selected Memory:</h5>
                    <p style="color: #495057;">{}</p>
                    <small style="color: #6c757d;">Type: {} | Date: {}</small>
                </div>
                """.format(selected_mem[1], selected_mem[3].title(), selected_mem[2][:16]), unsafe_allow_html=True)
                
                # Delete button with warning
                st.markdown("#### ⚠️ Danger Zone")
                col1, col2 = st.columns([1, 3])
                with col1:
                    if st.button("🗑️ Delete Memory", type="primary"):
                        conn = sqlite3.connect(st.session_state.assistant.db_path)
                        cursor = conn.cursor()
                        cursor.execute('DELETE FROM memories WHERE id = ?', (memory_id,))
                        deleted_count = cursor.rowcount
                        conn.commit()
                        conn.close()
                        
                        if deleted_count > 0:
                            st.success("✅ Memory deleted successfully!")
                            st.balloons()
                            st.rerun()
                        else:
                            st.error("❌ Failed to delete memory")
                with col2:
                    st.caption("⚠️ This action cannot be undone")
        else:
            st.info("No memories to delete")
    
    with tab6:
        st.subheader("System Settings")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("#### Memory Management")
            
            st.markdown("""
            <div style="background: #f8d7da; color: #721c24; padding: 1rem; border-radius: 8px; border-left: 4px solid #dc3545; margin: 1rem 0;">
                <h4>⚠️ Danger Zone</h4>
                <p>This will permanently delete ALL memories and cannot be undone.</p>
            </div>
            """, unsafe_allow_html=True)
            
            confirm_clear = st.checkbox("✅ I understand and want to delete ALL memories")
            
            col1, col2 = st.columns([1, 2])
            with col1:
                if st.button("🗑️ Clear All Memories", type="primary", disabled=not confirm_clear):
                    if st.session_state.assistant.clear_all_memories():
                        st.session_state.chat_history = []
                        st.success("✅ All memories cleared!")
                        st.balloons()
                        st.rerun()
                    else:
                        st.error("❌ Failed to clear memories")
            with col2:
                if not confirm_clear:
                    st.caption("⚠️ Check the box above to enable deletion")
        
        with col2:
            st.markdown("#### System Information")
            st.markdown("""
            <div style="background: #f8f9fa; padding: 1rem; border-radius: 8px; border-left: 4px solid #6c757d; color: #495057;">
                <h5 style="color: #495057;">🔧 System Information</h5>
                <ul style="list-style: none; padding: 0; color: #495057;">
                    <li>🗄️ <strong>Database:</strong> SQLite</li>
                    <li>🔍 <strong>Search:</strong> Semantic Similarity</li>
                    <li>🎤 <strong>Voice Input:</strong> {}</li>
                    <li>📚 <strong>Total Memories:</strong> {}</li>
                    <li>🕐 <strong>Last Updated:</strong> {}</li>
                </ul>
            </div>
            """.format(
                '✅ Available' if VOICE_AVAILABLE else '❌ Not Available',
                st.session_state.assistant.get_memory_count(),
                datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            ), unsafe_allow_html=True)

if __name__ == "__main__":
    main()