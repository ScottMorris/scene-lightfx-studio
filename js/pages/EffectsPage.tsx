import React, {useCallback, useEffect, useState} from "react";

export function EffectsPage({hass, onImported, onChanged}: {hass: any, onImported: () => void, onChanged: () => void}): React.JSX.Element {
    const [data, setData] = useState<any>({layouts: {}, running: {}, effects: []});
    const [layout, setLayout] = useState("");
    const [name, setName] = useState("");
    const [profileName, setProfileName] = useState("");
    const [groupName, setGroupName] = useState("");
    const [groupLayouts, setGroupLayouts] = useState("");
    const [light, setLight] = useState("");
    const [effect, setEffect] = useState("fire");
    const [color, setColor] = useState("#ff9d32");
    const [color2, setColor2] = useState("#ffffff");
    const [facets, setFacets] = useState(3);
    const [brightness, setBrightness] = useState(70);
    const [speed, setSpeed] = useState(35);
    const [message, setMessage] = useState("");
    const refresh = useCallback(() => hass.callWS({type: "scene_lightfx_studio/effects"}).then(setData).catch((e: any) => setMessage(e.message)), [hass]);
    useEffect(() => {
        refresh();
    }, [refresh]);
    const action = async (action: string, details: any) => {
        try {
            await hass.callWS({type: "scene_lightfx_studio/effect_action", action, data: details});
            setMessage("");
            await refresh();
            onChanged();
        } catch (e: any) {
            setMessage(e?.message ?? String(e));
        }
    };
    const service = async (name: string, details: any) => {
        try {
            await hass.callService("scene_lightfx_studio", name, details);
            setMessage("");
            await refresh();
            onChanged();
        } catch (e: any) {
            setMessage(e?.message ?? String(e));
        }
    };
    const chosen = data.layouts[layout];
    const lights = Object.keys(hass.states ?? {}).filter(id => id.startsWith("light.")).sort();
    return <div className={"sp-field"}>
        <h2>LightFX effects and layouts</h2>
        {message && <p role={"alert"}>{message}</p>}
        <div className={"sp-chips wrap"}>
            <input className={"sp-input"} placeholder={"New layout name"} value={name} onChange={e => setName(e.target.value)}/>
            <button className={"sp-btn"} disabled={!name.trim()} onClick={async () => {
                await action("create_layout", {name}); setName("");
            }}>Create layout</button>
            <button className={"sp-btn"} onClick={async () => {
                try {
                    const result = await hass.callWS({type: "scene_lightfx_studio/import_originals"}); setMessage(JSON.stringify(result)); onImported(); await refresh();
                } catch (e: any) {
                    setMessage(e?.message ?? String(e));
                }
            }}>Import from original integrations</button>
        </div>
        <label>Layout <select className={"sp-input"} value={layout} onChange={e => setLayout(e.target.value)}>
            <option value={""}>Choose a layout</option>
            {Object.entries<any>(data.layouts).filter(([id]) => !id.startsWith("scene_")).map(([id, l]) => <option key={id} value={id}>{l.name}</option>)}
        </select></label>
        <details>
            <summary>Profiles and groups</summary>
            <div className={"sp-chips wrap"}>
                <input className={"sp-input"} placeholder={"Profile name"} value={profileName} onChange={e => setProfileName(e.target.value)}/>
                <button className={"sp-btn"} disabled={!profileName.trim()} onClick={() => service("create_profile", {name: profileName, config: {effect, color: [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16)), ...(effect === "disco" ? {color2: [1, 3, 5].map(i => parseInt(color2.slice(i, i + 2), 16)), facets} : {}), brightness, speed}})}>Save current effect as profile</button>
            </div>
            {Object.entries<any>(data.profiles ?? {}).map(([id, profile]) => <div className={"sp-chips wrap"} key={id}>
                <span>{profile.name}</span>
                <button className={"sp-btn"} disabled={!layout} onClick={() => service("start_effect", {layout_id: layout, ...profile.config})}>Run on selected layout</button>
                <button className={"sp-btn"} onClick={() => service("delete_profile", {profile_id: id})}>Delete profile</button>
            </div>)}
            <div className={"sp-chips wrap"}>
                <input className={"sp-input"} placeholder={"Group ID"} value={groupName} onChange={e => setGroupName(e.target.value)}/>
                <input className={"sp-input"} placeholder={"Layout IDs, separated by commas"} value={groupLayouts} onChange={e => setGroupLayouts(e.target.value)}/>
                <button className={"sp-btn"} disabled={!groupName.trim() || !groupLayouts.trim()} onClick={() => service("create_group", {group_id: groupName, layout_ids: groupLayouts.split(",").map(s => s.trim()).filter(Boolean)})}>Save group</button>
            </div>
            {Object.entries<any>(data.groups ?? {}).map(([id, ids]) => <div className={"sp-chips wrap"} key={id}>
                <span>{id}: {ids.join(", ")}</span>
                <button className={"sp-btn"} onClick={() => service("start_layout_group", {group_id: id, effect, color: [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16)), ...(effect === "disco" ? {color2: [1, 3, 5].map(i => parseInt(color2.slice(i, i + 2), 16)), facets} : {}), brightness, speed})}>Run group</button>
                <button className={"sp-btn"} onClick={() => service("delete_group", {group_id: id})}>Delete group</button>
            </div>)}
        </details>
        {chosen && <>
            <div className={"sp-chips wrap"}>
                <select className={"sp-input"} value={light} onChange={e => setLight(e.target.value)}><option value={""}>Choose a light</option>{lights.map(id => <option key={id} value={id}>{hass.states[id].attributes.friendly_name ?? id}</option>)}</select>
                <button className={"sp-btn"} disabled={!light} onClick={() => action("add_light", {layout_id: layout, entity_id: light, x: 50, y: 50})}>Add light</button>
                <button className={"sp-btn"} onClick={() => {
                    if (window.confirm("Delete this layout?")) {
                        action("remove_layout", {layout_id: layout}); setLayout("");
                    }
                }}>Delete layout</button>
            </div>
            {(chosen.lights ?? []).map((point: any) => <div className={"sp-chips wrap"} key={point.entity_id}>
                <span>{point.entity_id}</span>
                {(["x", "y", "z"] as const).map(axis => <label key={axis}>{axis.toUpperCase()} <input type={"number"} min={0} max={100} defaultValue={point[axis] ?? 0} onBlur={e => action("add_light", {...point, layout_id: layout, [axis]: Number(e.target.value)})}/></label>)}
                <label>Zone <select value={point.zone} onChange={e => action("add_light", {...point, layout_id: layout, zone: e.target.value})}>{["other", "ceiling", "wall", "accent", "floor"].map(z => <option key={z}>{z}</option>)}</select></label>
                <button className={"sp-btn"} onClick={() => action("remove_light", {layout_id: layout, entity_id: point.entity_id})}>Remove</button>
            </div>)}
            <div className={"sp-chips wrap"}>
                <label>Effect <select value={effect} onChange={e => {
                    setEffect(e.target.value);
                    if (e.target.value === "disco") {
                        setColor("#ffffff");
                        setColor2("#ffffff");
                    }
                }}>{data.effects.map((e: string) => <option key={e} value={e}>{e.replace(/_/g, " ")}</option>)}</select></label>
                <label>Color <input type={"color"} value={color} onChange={e => setColor(e.target.value)}/></label>
                {effect === "disco" && <label>Second color <input type={"color"} value={color2} onChange={e => setColor2(e.target.value)}/></label>}
                {effect === "disco" && <label>Reflecting sides <input type={"number"} min={1} max={8} value={facets} onChange={e => setFacets(Number(e.target.value))}/></label>}
                <label>Brightness <input type={"number"} min={0} max={100} value={brightness} onChange={e => setBrightness(Number(e.target.value))}/></label>
                <label>Speed <input type={"number"} min={1} max={100} value={speed} onChange={e => setSpeed(Number(e.target.value))}/></label>
                <button className={"sp-btn primary"} onClick={() => action("start", {layout_id: layout, effect, color: [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16)), ...(effect === "disco" ? {color2: [1, 3, 5].map(i => parseInt(color2.slice(i, i + 2), 16)), facets} : {}), brightness, speed})}>Start</button>
                <button className={"sp-btn"} onClick={() => action("stop", {layout_id: layout, restore: true})}>Stop and restore</button>
            </div>
            <p>{data.running[layout]?.running ? `Running: ${data.running[layout].current_effect}` : "Stopped"}</p>
        </>}
    </div>;
}
