import { useEffect, useState } from "react";
import { request } from "../api/client";

type Profile = { email: string; display_name: string; avatar_path: string | null };

export function ProfileCard({ token }: { token: string }) {
  const [profile, setProfile] = useState<Profile>();

  useEffect(() => {
    request<Profile>("GET", "/profile", token).then(setProfile);
  }, [token]);

  if (!profile) return <p>Loading</p>;
  return (
    <section>
      {profile.avatar_path && <img src={`/avatars/${profile.avatar_path}`} alt="" />}
      <h2>{profile.display_name || profile.email}</h2>
    </section>
  );
}
