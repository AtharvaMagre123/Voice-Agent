import { useEffect, useState } from "react";
import {
  LiveKitRoom,
  RoomAudioRenderer,
  useRoomContext,
} from "@livekit/components-react";
import { supabase } from "./lib/supabase";

import { RoomEvent } from "livekit-client";
import "@livekit/components-styles";

interface TokenResponse {
  serverUrl: string;
  participantName: string;
  participantToken: string;
}
function DataChannelDemo() {
  const room = useRoomContext();

  const [message, setMessage] = useState("No response yet");

  useEffect(() => {
    function handleDataReceived(payload: Uint8Array) {
      const receivedMessage = new TextDecoder().decode(payload);

      console.log("DATA RECEIVED:", receivedMessage);

      setMessage(receivedMessage);
    }

    room.on(RoomEvent.DataReceived, handleDataReceived);

    return () => {
      room.off(RoomEvent.DataReceived, handleDataReceived);
    };
  }, [room]);

  async function sendPing() {
    try {
      await room.localParticipant.publishData(
        new TextEncoder().encode("ping"),
        { reliable: true },
      );

      setMessage("Ping sent. Waiting for response...");
    } catch (error) {
      console.error("Failed to send ping:", error);
      setMessage("Failed to send ping");
    }
  }

  return (
    <div style={{ marginTop: "30px" }}>
      <h3>Data Channel Demo</h3>

      <button onClick={sendPing}>Send Ping</button>

      <p>Agent response: {message}</p>
    </div>
  );
}
function App() {
  const [tokenData, setTokenData] = useState<TokenResponse | null>(null);
  const [status, setStatus] = useState("Not connected");
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authMode, setAuthMode] = useState<"login" | "signup">("login");
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [authMessage, setAuthMessage] = useState("");

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => {
      setIsAuthenticated(!!data.session);
    });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      setIsAuthenticated(!!session);
    });

    return () => subscription.unsubscribe();
  }, []);
  async function connectToRoom() {
    try {
      setError("");
      setStatus("Getting access token...");
      const {
        data: { session },
        error: sessionError,
      } = await supabase.auth.getSession();

      if (sessionError || !session) {
        throw new Error("Please log in before connecting.");
      }

      const response = await fetch("http://127.0.0.1:8000/token", {
        headers: {
          Authorization: `Bearer ${session.access_token}`,
        },
      });
      if (!response.ok) {
        throw new Error("Could not get access token");
      }

      const data: TokenResponse = await response.json();

      setTokenData(data);
      setStatus("Connecting to LiveKit...");
    } catch (err) {
      setStatus("Connection failed");
      setError(err instanceof Error ? err.message : "Unknown error");
    }
  }

  async function handleAuth() {
    setError("");
    setAuthMessage("");

    try {
      if (authMode === "signup") {
        const { data, error } = await supabase.auth.signUp({
          email,
          password,
        });

        if (error) throw error;

        if (!data.session) {
          setAuthMessage(
            "Account created! Check your email to confirm your account.",
          );
        } else {
          setAuthMessage("Account created successfully!");
        }
      } else {
        const { error } = await supabase.auth.signInWithPassword({
          email,
          password,
        });

        if (error) throw error;

        setAuthMessage("Logged in successfully!");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    }
  }

  async function handleLogout() {
    const { error } = await supabase.auth.signOut();

    if (error) {
      setError(error.message);
      return;
    }

    setTokenData(null);
    setStatus("Not connected");
    setAuthMessage("Logged out successfully!");
  }

  return (
    <div style={{ padding: "40px", fontFamily: "Arial" }}>
      <h1>My Voice Assistant</h1>

      <p>Status: {status}</p>

      {error && <p style={{ color: "red" }}>{error}</p>}
      {authMessage && <p>{authMessage}</p>}
      {!isAuthenticated ? (
        <div>
          <h2>{authMode === "login" ? "Login" : "Create Account"}</h2>

          <input
            type="email"
            placeholder="Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />

          <input
            type="password"
            placeholder="Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />

          <button onClick={handleAuth}>
            {authMode === "login" ? "Login" : "Sign Up"}
          </button>

          <button
            onClick={() =>
              setAuthMode(authMode === "login" ? "signup" : "login")
            }
          >
            {authMode === "login"
              ? "Create an account"
              : "Already have an account? Login"}
          </button>
        </div>
      ) : !tokenData ? (
        <div>
          <p>Authenticated successfully!</p>
          <button onClick={connectToRoom}>Connect</button>
          <button onClick={handleLogout}>Logout</button>
        </div>
      ) : (
        <LiveKitRoom
          serverUrl={tokenData.serverUrl}
          token={tokenData.participantToken}
          connect={true}
          audio={{
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          }}
          onConnected={() => setStatus("Connected to LiveKit!")}
          onDisconnected={() => setStatus("Disconnected")}
          onError={(error) => setError(error.message)}
        >
          <RoomAudioRenderer />

          <p>Participant: {tokenData.participantName}</p>
          <p>Microphone connection requested.</p>

          <DataChannelDemo />
        </LiveKitRoom>
      )}
    </div>
  );
}

export default App;
