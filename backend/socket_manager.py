"""
WebSocket Event Manager
Handles all Socket.IO events for real-time communication
"""

from flask_socketio import emit, join_room, leave_room
from flask import request
import logging

from sessions.session_manager import session_manager
from config import Config

logger = logging.getLogger(__name__)


def register_socket_events(socketio):
    """Register all Socket.IO event handlers"""
    
    @socketio.on('connect')
    def handle_connect():
        """Handle client connection"""
        logger.info(f"Client connected: {request.sid}")
        emit('connected', {'status': 'success', 'socket_id': request.sid})
    
    @socketio.on('disconnect')
    def handle_disconnect():
        """Handle client disconnection"""
        logger.info(f"Client disconnected: {request.sid}")
        
        # Remove user from session
        session = session_manager.remove_user_by_socket(request.sid)
        if session:
            # Notify other users in session
            emit('user_left', {
                'session_id': session.session_id,
                'active_users': len(session.users)
            }, room=session.session_id, skip_sid=request.sid)
    
    @socketio.on('create_session')
    def handle_create_session(data=None):
        """Create new session"""
        try:
            session = session_manager.create_session()
            logger.info(f"Session created: {session.code}")
            
            emit('session_created', {
                'status': 'success',
                'session_id': session.code,  # Send code as session_id
                'code': session.code
            })
        except Exception as e:
            logger.error(f"Error creating session: {e}")
            emit('error', {'message': 'Failed to create session'})
    
    @socketio.on('join_session')
    def handle_join_session(data):
        """Join existing session"""
        try:
            session_id = data.get('session_id') or data.get('code')
            user_name = data.get('user_name') or data.get('name', 'User')
            mode = data.get('mode', 'hearing')  # 'hearing' or 'deaf'
            
            if not session_id:
                emit('error', {'message': 'Session ID required'})
                return
            
            # Map mode to role
            role = Config.ROLE_HEARING if mode == 'hearing' else Config.ROLE_DEAF
            
            # Get session by code
            session = session_manager.get_session_by_code(session_id)
            if not session:
                emit('error', {'message': 'Session not found. Please check the code.'})
                return
            
            # Generate user_id from socket
            user_id = request.sid
            
            # Add user to session
            user = session_manager.add_user_to_session(
                session.session_id,
                user_id,
                role,
                request.sid,
                user_name
            )
            
            if not user:
                emit('error', {'message': 'Failed to join session'})
                return
            
            # Join Socket.IO room
            join_room(session.session_id)
            
            logger.info(f"User {user_name} ({user_id}) joined session {session_id} as {mode}")
            
            # Notify user
            emit('session_joined', {
                'status': 'success',
                'session_id': session.session_id,
                'user_id': user_id,
                'role': role,
                'session_info': session.to_dict()
            })
            
            # Notify other users
            emit('user_joined', {
                'user_id': user_id,
                'user_name': user_name,
                'role': role,
                'active_users': len(session.users)
            }, room=session.session_id, skip_sid=request.sid)
            
        except Exception as e:
            logger.error(f"Error joining session: {e}")
            import traceback
            traceback.print_exc()
            emit('error', {'message': 'Failed to join session'})
    
    @socketio.on('leave_session')
    def handle_leave_session(data):
        """Handle user leaving session"""
        try:
            session_id = data.get('session_id')
            
            # Remove user from session
            session = session_manager.remove_user_by_socket(request.sid)
            if session:
                leave_room(session.session_id)
                # Notify other users in session
                emit('user_left', {
                    'session_id': session.session_id,
                    'active_users': len(session.users)
                }, room=session.session_id)
        except Exception as e:
            logger.error(f"Error leaving session: {e}")
    
    @socketio.on('send_message')
    def handle_send_message(data):
        """Handle text message from React frontend"""
        try:
            session_id = data.get('session_id')
            sender = data.get('sender')
            message = data.get('message')
            mode = data.get('mode', 'hearing')
            
            if not all([session_id, sender, message]):
                emit('error', {'message': 'Missing required fields'})
                return
            
            # Get session
            session = session_manager.get_session_by_code(session_id)
            if not session:
                emit('error', {'message': 'Session not found'})
                return
            
            logger.info(f"Message from {sender} in {session_id}: {message}")
            
            # Process based on mode
            role = Config.ROLE_HEARING if mode == 'hearing' else Config.ROLE_DEAF
            
            if role == Config.ROLE_HEARING:
                # Hearing user: generate tokens for deaf user to see signs
                from pipelines.hearing_pipeline import hearing_pipeline
                result = hearing_pipeline.process_text(message)
                
                # Broadcast message to all users in session
                emit('message', {
                    'sender': sender,
                    'mode': mode,
                    'text': message,
                    'normalized_text': result.get('normalized_text', message),
                    'tokens': result.get('tokens', []),
                    'type': 'text'
                }, room=session_id)
            else:
                # Deaf user: generate tokens so they can replay their own messages
                from pipelines.hearing_pipeline import hearing_pipeline
                result = hearing_pipeline.process_text(message)
                
                # Broadcast message to all users in session
                emit('message', {
                    'sender': sender,
                    'mode': mode,
                    'text': message,
                    'normalized_text': result.get('normalized_text', message),
                    'tokens': result.get('tokens', []),
                    'type': 'text'
                }, room=session_id)
            
        except Exception as e:
            logger.error(f"Error sending message: {e}")
            import traceback
            traceback.print_exc()
            emit('error', {'message': 'Failed to send message'})
    
    @socketio.on('start_voice_input')
    def handle_start_voice_input(data):
        """Start voice input"""
        logger.info(f"Voice input started for session {data.get('session_id')}")
        # Voice processing will happen when audio chunks are sent
    
    @socketio.on('stop_voice_input')
    def handle_stop_voice_input(data):
        """Stop voice input"""
        logger.info(f"Voice input stopped for session {data.get('session_id')}")
    
    @socketio.on('start_sign_input')
    def handle_start_sign_input(data):
        """Start sign input"""
        logger.info(f"Sign input started for session {data.get('session_id')}")
        # Sign detection will happen when video frames are sent
    
    @socketio.on('stop_sign_input')
    def handle_stop_sign_input(data):
        """Stop sign input"""
        logger.info(f"Sign input stopped for session {data.get('session_id')}")
    
    @socketio.on('send_text')
    def handle_send_text(data):
        """Handle text message"""
        try:
            user_id = data.get('user_id')
            text = data.get('text')
            
            if not all([user_id, text]):
                emit('error', {'message': 'Missing required fields'})
                return
            
            # Get user's session
            session = session_manager.get_user_session(user_id)
            if not session:
                emit('error', {'message': 'Not in a session'})
                return
            
            user = session.get_user(user_id)
            if not user:
                emit('error', {'message': 'User not found'})
                return
            
            logger.info(f"Text from {user.name} ({user_id}, {user.role}): {text}")
            
            # Process based on sender role
            if user.role == Config.ROLE_HEARING:
                # Hearing user: generate tokens for deaf user to see signs
                from pipelines.hearing_pipeline import hearing_pipeline
                result = hearing_pipeline.process_text(text)
                
                # Broadcast message to all users in session with tokens
                emit('receive_message', {
                    'sender_id': user_id,
                    'sender_name': user.name,
                    'sender_role': user.role,
                    'text': text,
                    'normalized_text': result.get('normalized_text', text),
                    'tokens': result.get('tokens', []),
                    'token_count': result.get('token_count', 0),
                    'total_duration': result.get('total_duration', 0),
                    'type': 'text'
                }, room=session.session_id)
            else:
                # Deaf user: generate tokens so they can replay their own messages
                # Hearing user will get text/TTS, deaf user can replay signs
                from pipelines.hearing_pipeline import hearing_pipeline
                result = hearing_pipeline.process_text(text)
                
                # Broadcast message to all users in session WITH tokens
                emit('receive_message', {
                    'sender_id': user_id,
                    'sender_name': user.name,
                    'sender_role': user.role,
                    'text': text,
                    'normalized_text': result.get('normalized_text', text),
                    'tokens': result.get('tokens', []),  # Include tokens for replay
                    'token_count': result.get('token_count', 0),
                    'total_duration': result.get('total_duration', 0),
                    'type': 'fingerspelling'
                }, room=session.session_id)
            
        except Exception as e:
            logger.error(f"Error sending text: {e}")
            import traceback
            traceback.print_exc()
            emit('error', {'message': 'Failed to send message'})
    
    @socketio.on('send_voice')
    def handle_send_voice(data):
        """Handle voice input (Phase 2)"""
        try:
            import base64
            from pipelines.hearing_pipeline import hearing_pipeline
            
            user_id = data.get('user_id')
            audio_base64 = data.get('audio')  # Base64 encoded audio
            
            if not all([user_id, audio_base64]):
                emit('error', {'message': 'Missing required fields'})
                return
            
            # Get user's session
            session = session_manager.get_user_session(user_id)
            if not session:
                emit('error', {'message': 'Not in a session'})
                return
            
            user = session.get_user(user_id)
            if not user:
                emit('error', {'message': 'User not found'})
                return
            
            # Decode audio
            try:
                audio_bytes = base64.b64decode(audio_base64)
                logger.info(f"Received audio from {user.name}: {len(audio_bytes)} bytes")
            except Exception as e:
                logger.error(f"Failed to decode audio: {e}")
                emit('error', {'message': 'Invalid audio data'})
                return
            
            logger.info(f"Processing voice from {user.name} ({user_id})...")
            
            # Process through hearing pipeline
            result = hearing_pipeline.process_audio(audio_bytes)
            
            if not result['success']:
                logger.error(f"Voice processing failed: {result.get('error', 'Unknown error')}")
                emit('error', {'message': 'Voice processing failed', 'details': result.get('error', '')})
                return
            
            logger.info(f"✓ Transcription successful!")
            logger.info(f"  Original text: '{result['original_text']}'")
            logger.info(f"  Normalized text: '{result['normalized_text']}'")
            logger.info(f"  Detected language: {result.get('language', 'unknown')}")
            logger.info(f"  Token count: {result['token_count']}")
            
            # Broadcast message with tokens to all users in session
            emit('receive_message', {
                'sender_id': user_id,
                'sender_name': user.name,
                'sender_role': user.role,
                'text': result['original_text'],
                'normalized_text': result['normalized_text'],
                'tokens': result['tokens'],
                'token_count': result['token_count'],
                'total_duration': result['total_duration'],
                'type': 'voice'
            }, room=session.session_id)
            
        except Exception as e:
            logger.error(f"Error processing voice: {e}")
            import traceback
            traceback.print_exc()
            emit('error', {'message': 'Failed to process voice'})
    
    @socketio.on('send_gesture_frame')
    def handle_send_gesture_frame(data):
        """Handle gesture frame (Phase 3)"""
        # Placeholder for Phase 3
        emit('error', {'message': 'Gesture input not yet implemented'})
