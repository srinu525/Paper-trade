import { io } from 'socket.io-client';

export function connectSocket(backendBase) {
    const url = backendBase.replace(/\/+$/, '');
    console.log('Connecting Socket.IO to:', url);
    const socket = io(url, {
        // allow websocket + polling; avoid forcing cookies/CORS unless needed
        transports: ['polling', 'websocket'],
        reconnection: true,
        reconnectionAttempts: Infinity,
        reconnectionDelay: 1000,
        reconnectionDelayMax: 5000,
        timeout: 30000,
        // don't set withCredentials by default (no cookie auth used). Setting
        // withCredentials true would require server CORS allow_credentials=true.
    });
    socket.on('connect', () => {
        console.log('Socket.IO connected:', socket.id, 'Origin:', window.location.origin);
    });
    socket.on('connect_error', (err) => {
        console.error('Socket.IO connect error:', err.message, 'Origin:', window.location.origin);
    });
    return socket;
}