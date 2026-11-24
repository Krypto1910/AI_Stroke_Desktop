from streamlit.components.v2 import component


# Stop the polling child by rerendering its parent once the export completes.
notify_export_finished = component(
    "cta_export_finished",
    js="export default ({data, setTriggerValue}) => setTriggerValue('complete', data);",
)
