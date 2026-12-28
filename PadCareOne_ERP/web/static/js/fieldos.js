/* PadCareOne ERP — FieldOS workspace: installations, service tickets, field days.
 * Client action `pc_fieldos` (dashboard / calendar / myday / trackers) plus the
 * `pc-workflow` form widget exposing each FRD gate as a guided action dialog. */
(function (PC) {
  'use strict';
  PC.clientActions = PC.clientActions || {};
  var F = PC.fieldos = PC.fieldos || {};

  var ROLE = {
    TECH: 'padcareone.group_technician', SUP: 'padcareone.group_supervisor',
    OPS: 'padcareone.group_ops', WHS: 'padcareone.group_warehouse',
    CS: 'padcareone.group_cs', ONB: 'padcareone.group_onboarding',
    FIN: 'padcareone.group_finance', CEO: 'padcareone.group_ceo',
    ADM: 'padcareone.group_admin',
  };
  F.ROLE = ROLE;

  var STATE_LABEL = {
    draft: 'Reservation Pending', scheduled: 'Scheduled', gate_pass_pending: 'Gate Pass Pending',
    route_planned: 'Route Planned', technician_assigned: 'Technician Assigned',
    installation_in_progress: 'Installation In Progress', proof_captured: 'Proof Captured',
    verified: 'Verified', completed: 'Completed', on_hold: 'On Hold', deferred: 'Deferred',
    rescheduled: 'Rescheduled', cancelled: 'Cancelled', open: 'Open', assigned: 'Assigned',
    in_progress: 'In Progress', pending_customer: 'Pending Customer', resolved: 'Resolved',
    closed: 'Closed', escalated: 'Escalated', reopened: 'Reopened', within_tat: 'Within TAT',
    tat_breached: 'TAT Breached', planning: 'Planning', route_published: 'Route Published',
    loaded: 'Loaded', in_field: 'In Field', closing: 'Closing',
    closed_with_exceptions: 'Closed with Exceptions', planned: 'Planned', missed: 'Missed',
    published: 'Published', locked: 'Locked', pending: 'Pending', approved: 'Approved',
    not_required: 'Not Required', rejected: 'Rejected', withdrawn: 'Withdrawn', ok: 'OK', damaged: 'Damaged',
  };
  var STATE_CLS = {
    completed: 'badge-good', verified: 'badge-info', proof_captured: 'badge-warn',
    installation_in_progress: 'badge-warn', technician_assigned: 'badge-info', route_planned: 'badge-info',
    gate_pass_pending: 'badge-warn', scheduled: 'badge-info', draft: 'badge-neutral', on_hold: 'badge-warn',
    deferred: 'badge-warn', rescheduled: 'badge-info', cancelled: 'badge-neutral', open: 'badge-info',
    assigned: 'badge-info', in_progress: 'badge-warn', pending_customer: 'badge-warn', resolved: 'badge-good',
    closed: 'badge-good', escalated: 'badge-bad', reopened: 'badge-warn', within_tat: 'badge-good',
    tat_breached: 'badge-bad', planning: 'badge-info', route_published: 'badge-info', loaded: 'badge-info',
    in_field: 'badge-warn', closing: 'badge-warn', closed_with_exceptions: 'badge-bad', planned: 'badge-neutral',
    missed: 'badge-bad', published: 'badge-info', locked: 'badge-good', pending: 'badge-warn',
    approved: 'badge-good', not_required: 'badge-neutral', rejected: 'badge-bad', ok: 'badge-good',
    damaged: 'badge-bad', high: 'badge-warn', urgent: 'badge-bad', medium: 'badge-info', low: 'badge-neutral',
  };
  F.label = function (v) { return STATE_LABEL[v] || String(v || '').replace(/_/g, ' '); };
  F.badge = function (v, label) {
    if (v === false || v === null || v === undefined || v === '') return '';
    return '<span class="badge ' + (STATE_CLS[String(v)] || 'badge-neutral') + '">' + esc(label || F.label(v)) + '</span>';
  };
  F.simpleBadge = function (v, cls) {
    if (v === false || v === null || v === undefined || v === '') return '';
    return '<span class="badge ' + (cls || 'badge-neutral') + '">' + esc(v) + '</span>';
  };

  function esc(v) { return PC.escape(v); }
  function m2o(v, d) { return Array.isArray(v) && v[1] ? v[1] : (d || ''); }
  function idOf(v) { return Array.isArray(v) ? v[0] : (v || 0); }
  function todayIso() { return PC.today(); }
  function addDays(iso, n) {
    var d = new Date(iso + 'T00:00:00');
    d.setDate(d.getDate() + n);
    return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
  }
  function can(roles) {
    for (var i = 0; i < roles.length; i++) if (PC.hasGroup(ROLE[roles[i]])) return true;
    return false;
  }
  F.can = can;

  /* ======================================================================
   * Action catalog (FRD gates). Each definition maps 1:1 to a model method.
   * ====================================================================== */
  function f(name, label, type, extra) { return Object.assign({ name: name, label: label, type: type || 'text' }, extra || {}); }
  var DEFER_OPTIONS = [['client_unavailable', 'Client unavailable / site closed'], ['site_not_ready', 'Site not ready'],
    ['access_denied', 'Access denied at gate'], ['power_network', 'Power / network unavailable'],
    ['asset_not_delivered', 'Asset not delivered'], ['weather', 'Weather / force majeure'], ['other', 'Other']];
  var MISSED_OPTIONS = [['site_closed', 'Site closed'], ['access_denied', 'Access denied'],
    ['client_unavailable', 'Client unavailable / SPOC absent'], ['asset_not_available', 'Asset not available'],
    ['safety_issue', 'Safety issue'], ['other', 'Other']];
  var QUEUE_OPTIONS = [['kam', 'KAM'], ['onboarding', 'Onboarding'], ['customer_support', 'Customer Support']];
  var MODE_OPTIONS = [['remote_guidance', 'Remote guidance'], ['next_visit', 'Attach to next visit'],
    ['ad_hoc_visit', 'Ad-hoc visit'], ['replacement_asset', 'Replacement asset'], ['service_credit', 'Service credit']];
  var ROOT_CAUSE_OPTIONS = [['consumable_empty', 'Consumable empty'], ['dispenser_jam', 'Dispenser / VM jam'],
    ['accessory_worn', 'Accessory worn / missing'], ['power_issue', 'Power issue'], ['network_issue', 'Network / connectivity issue'],
    ['site_access', 'Site access issue'], ['usage_error', 'User / usage error'], ['damage', 'Physical damage'], ['other', 'Other']];

  F.DEFS = {
    'padcare.installation': [
      { name: 'action_reserve', label: 'Reserve stock', roles: ['WHS', 'CS', 'ONB', 'SUP', 'OPS'], states: ['draft', 'on_hold'],
        hint: 'S1: record the reservation reference, qty, VM serials/lot and validity. Blocked sites can be put On Hold.',
        fields: [f('reservation_ref', 'Reservation reference', 'text', { required: true }),
          f('reserved_qty', 'Reserved quantity', 'number', { from: 'required_qty' }),
          f('reserved_serials', 'Reserved serials / lots', 'text', { from: 'reserved_serials' }),
          f('reservation_valid_till', 'Reservation valid till', 'date', { required: true }),
          f('asset_class', 'Asset class', 'text', { from: 'asset_class' }),
          f('shortage_reason', 'Shortage / revised plan reason', 'textarea', { help: 'Mandatory when reserved quantity is below the required quantity (partial plan).' })] },
      { name: 'action_hold', label: 'Put On Hold', roles: ['WHS', 'SUP', 'OPS', 'CS'], states: ['draft', 'on_hold', 'scheduled', 'gate_pass_pending', 'route_planned'],
        fields: [f('reason', 'Hold reason', 'textarea', { required: true })] },
      { name: 'action_override_invoice_exception', label: 'Override invoice copy exception', roles: ['SUP'],
        when: function (r) { return !!r.invoice_required && !r.invoice_exception_approved; },
        fields: [f('reason', 'Supervisor override reason', 'textarea', { required: true })] },
      { name: 'action_dispatch', label: 'Dispatch & issue challan', roles: ['WHS', 'SUP'], states: ['draft'],
        when: function (r) { return !!r.reservation_active; },
        hint: 'S2: challan lines must equal issued lines; VM serials must be on the challan.',
        fields: [f('challan_no', 'Delivery challan no.', 'text', { required: true }),
          f('challan_qty', 'Challan quantity', 'number', { from: 'reserved_qty' }),
          f('challan_serials', 'VM serials on challan', 'text', { from: 'reserved_serials' }),
          f('challan_date', 'Challan date', 'date', { default: todayIso }),
          f('invoice_copy_attached', 'Invoice copy attached', 'checkbox', {}),
          f('invoice_required', 'Last service (invoice copy required)', 'checkbox', { from: 'invoice_required' })] },
      { name: 'action_record_survey', label: 'Record pre-install survey', roles: ['SUP'],
        when: function (r) { return r.state !== 'completed' && r.state !== 'cancelled' && r.state !== 'deferred'; },
        hint: 'S3: survey is mandatory before scheduling. Mounting space and power must be confirmed.',
        fields: [f('mounting_space', 'Mounting space available', 'checkbox', { default: true }),
          f('power', 'Power supply available', 'checkbox', { default: true }),
          f('network', 'Network availability', 'text', { placeholder: 'Airtel / VI / JIO', default: 'Airtel', required: true }),
          f('network_type', 'Network type', 'text', { placeholder: 'Broadband / SIM' }),
          f('extra_locations', 'Extra in-site locations', 'number', { from: 'extra_locations', default: 0 }),
          f('gate_pass_required', 'Gate pass required', 'checkbox', { from: 'gate_pass_required' }),
          f('survey_date', 'Survey date', 'date', { default: todayIso }),
          f('client_poc', 'Client POC at survey', 'text', { from: 'contact_person' }),
          f('estimated_minutes', 'Estimated installation minutes', 'number', { from: 'survey_estimated_minutes', default: 60 }),
          f('entry_parameters', 'Entry process / gate parameters', 'textarea', { from: 'survey_entry_parameters' }),
          f('override_reason', 'Manager override (after 2 failed attempts)', 'text')] },
      { name: 'action_schedule', label: 'Schedule installation', roles: ['SUP'], states: ['draft', 'on_hold'],
        when: function (r) { return !!r.reservation_active && !!r.survey_done; },
        hint: 'The installation date must be on/after the survey, inside reservation validity and with a time slot.',
        fields: [f('install_date', 'Installation date', 'date', { from: 'required_date', required: true }),
          f('install_time_slot', 'Time slot', 'text', { placeholder: '10:00 - 12:00', from: 'install_time_slot', required: true })] },
      { name: 'action_record_gate_pass', label: 'Record gate pass', roles: ['OPS', 'SUP'], states: ['gate_pass_pending'],
        fields: [f('gate_pass_no', 'Gate pass no.', 'text', { required: true }),
          f('issuer', 'Issued by', 'text', { required: true }),
          f('valid_from', 'Valid from', 'date', { default: todayIso }),
          f('valid_to', 'Valid to', 'date', { default: todayIso })] },
      { name: 'action_mark_gate_pass_not_required', label: 'Confirm gate pass not required', roles: ['OPS', 'SUP'], states: ['scheduled'],
        when: function (r) { return !r.gate_pass_required; },
        fields: [f('note', 'Note (optional)', 'text')] },
      { name: 'action_plan_route', label: 'Plan route / beat', roles: ['OPS', 'SUP'], states: ['scheduled'],
        hint: 'S5: plan the route on a day prior to the visit. Manual sequencing needs a reason.',
        fields: [f('route_date', 'Route date (before visit)', 'date', { default: function (r) { return addDays(r.install_date || todayIso(), -1); } }),
          f('sequence', 'Sequence', 'number', { from: 'route_sequence', default: 1 }),
          f('eta', 'ETA', 'text', { from: 'route_eta', default: '09:00' }),
          f('stop_minutes', 'Stop duration (min)', 'number', { from: 'stop_minutes', default: 30 }),
          f('technician_id', 'Technician', 'm2o', { rel: 'padcare.field.technician', from: 'technician_id' }),
          f('vehicle_id', 'Vehicle', 'm2o', { rel: 'padcare.field.vehicle', from: 'vehicle_id' }),
          f('beat_id', 'Beat plan', 'm2o', { rel: 'padcare.field.beat', from: 'beat_id' }),
          f('route_mode', 'Route mode', 'select', { options: [['optimized', 'Optimised'], ['manual', 'Manual']], default: 'optimized' }),
          f('route_reason', 'Manual / maps failure reason', 'textarea')] },
      { name: 'action_assign_technician', label: 'Assign technician & acknowledge load', roles: ['SUP'], states: ['route_planned'],
        fields: [f('technician_id', 'Accountable technician', 'm2o', { rel: 'padcare.field.technician', from: 'technician_id', required: true }),
          f('ppe_confirmed', 'PPE checklist confirmed', 'checkbox', { default: true }),
          f('load_ack', 'Load handover acknowledged', 'checkbox', { default: true }),
          f('load_ack_challan_no', 'Load ack challan no.', 'text', { from: 'challan_no' })] },
      { name: 'action_start_installation', label: 'Start installation', roles: ['TECH', 'SUP'], states: ['technician_assigned'], noFields: true },
      { name: 'action_record_installation', label: 'Record installation & sign-off', roles: ['TECH', 'SUP'], states: ['installation_in_progress'],
        hint: 'S7: installed qty cannot exceed the challan qty; VM serials must match the issued challan registry.',
        fields: [f('installed_serials', 'Installed serials / lots', 'text', { from: 'installed_serials', placeholder: 'VM-NT-001' }),
          f('installed_qty', 'Installed quantity', 'number', { from: 'required_qty' }),
          f('client_signature', 'Client signature / name', 'text', { from: 'client_signature', required: true }),
          f('actual_position', 'Actual position', 'text', { from: 'agreed_position' }),
          f('position_deviation_note', 'Position deviation note', 'textarea', { help: 'Required when the actual position differs from the agreed position.' })] },
      { name: 'action_capture_proof', label: 'Capture proof set', roles: ['TECH', 'SUP'], states: ['installation_in_progress'],
        when: function (r) { return Number(r.installed_qty || 0) > 0; },
        hint: 'PAR-902 proof set: site-context photo, installed-asset photo, geotag, timestamp and signed receipt. Geo-tag > 250 m is flagged (PAR-901).',
        fields: [f('site_photo', 'Site-context photo captured', 'checkbox', { default: true }),
          f('asset_photo', 'Installed-asset photo captured', 'checkbox', { default: true }),
          f('geotag', 'Geotag (lat,lng)', 'text', { default: '18.5913,73.7389', required: true }),
          f('geo_distance_m', 'Distance from site (m)', 'number', { default: 25 }),
          f('receipt', 'Signed receipt captured', 'checkbox', { default: true }),
          f('offline', 'Captured offline (queue for sync)', 'checkbox', {})] },
      { name: 'action_verify', label: 'Verify proof', roles: ['OPS'], states: ['proof_captured'],
        hint: 'S9: separate OPS verification. Rejecting the proof sends the installation back to Installation In Progress with a recapture due date.',
        fields: [f('approved', 'Approve proof', 'checkbox', { default: true }),
          f('reason_code', 'Rejection reason code (if rejecting)', 'text'),
          f('reason', 'Rejection reason (if rejecting)', 'textarea')] },
      { name: 'action_complete', label: 'Complete installation', roles: ['OPS'], states: ['verified'],
        hint: 'Unlocks billing handover and marks the Sales Order Installed.',
        fields: [f('remarks', 'Completion remarks', 'textarea', { from: 'remarks' })] },
      { name: 'action_defer', label: 'Defer installation', roles: ['SUP', 'OPS', 'CS'], states: ['scheduled', 'gate_pass_pending', 'route_planned', 'technician_assigned', 'deferred'],
        fields: [f('reason_code', 'Deferral reason', 'select', { options: DEFER_OPTIONS, default: 'client_unavailable', required: true }),
          f('new_date', 'Proposed new date', 'date'), f('notes', 'Deferral notes', 'textarea')] },
      { name: 'action_reschedule', label: 'Reschedule', roles: ['SUP', 'OPS'], states: ['deferred', 'rescheduled'],
        fields: [f('new_date', 'New installation date', 'date', { from: 'defer_new_date' })] },
      { name: 'action_cancel', label: 'Cancel installation', roles: ['OPS', 'SUP'], states: ['draft', 'scheduled', 'gate_pass_pending', 'route_planned', 'technician_assigned', 'deferred', 'on_hold'],
        btn: 'btn-danger', fields: [f('reason', 'Cancellation reason', 'textarea')] },
    ],

    'padcare.service.ticket': [
      { name: 'action_route', label: 'Route ticket', roles: ['CS', 'ONB'], states: ['open'],
        hint: 'S2: exactly one queue and one owner. Unverified requesters go to the KAM queue; the category drives the queue.',
        fields: [f('queue', 'Queue', 'select', { options: QUEUE_OPTIONS, default: 'customer_support', required: true }),
          f('owner_id', 'Owner', 'm2o', { rel: 'res.users', required: true })] },
      { name: 'action_assign', label: 'Assign resolution', roles: ['OPS', 'SUP', 'CS', 'FIN'], states: ['assigned', 'escalated', 'reopened'],
        hint: 'S5: ad-hoc visits need Supervisor approval; service credit needs Finance; replacement asset needs the replacement serial.',
        fields: [f('mode', 'Resolution mode', 'select', { options: MODE_OPTIONS, default: 'next_visit', required: true }),
          f('technician_id', 'Technician', 'm2o', { rel: 'padcare.field.technician', from: 'assigned_technician_id' }),
          f('note', 'Assignment note', 'textarea'),
          f('supervisor_approval', 'Supervisor approval (ad-hoc visits)', 'checkbox', {}),
          f('replacement_serial', 'Replacement serial (replacement asset)', 'text')] },
      { name: 'action_start', label: 'Start work', roles: ['TECH', 'SUP', 'OPS'], states: ['assigned', 'reopened', 'escalated'], noFields: true },
      { name: 'action_pending_customer', label: 'Pending Customer', roles: ['TECH', 'SUP', 'OPS', 'CS'], states: ['assigned', 'in_progress', 'escalated', 'reopened'],
        fields: [f('reason', 'Reason for waiting on customer', 'textarea', { required: true })] },
      { name: 'action_resume_from_customer', label: 'Resume work', roles: ['TECH', 'SUP', 'OPS', 'CS'], states: ['pending_customer'], noFields: true },
      { name: 'action_resolve', label: 'Resolve with proof', roles: ['TECH', 'SUP', 'OPS'], states: ['in_progress', 'pending_customer'],
        hint: 'S6: root-cause code, summary, proof photo and service-card link are mandatory.',
        fields: [f('root_cause_code', 'Root cause', 'select', { options: ROOT_CAUSE_OPTIONS, default: 'consumable_empty', required: true }),
          f('resolution_summary', 'Resolution summary', 'textarea', { required: true }),
          f('proof_photo', 'Proof photo captured', 'checkbox', { default: true }),
          f('service_card_ref', 'Service card ref', 'text', { required: true }),
          f('readings', 'Readings / meter', 'text'),
          f('replacement_serial', 'Replacement serial', 'text')] },
      { name: 'action_accept_unlinked', label: 'Accept unlinked ticket (KAM review)', roles: ['CS'],
        when: function (r) { return !!r.unlinked_flag && !r.unlinked_accepted && r.state !== 'closed' && r.state !== 'cancelled'; },
        fields: [f('reason', 'KAM review reason', 'textarea', { required: true })] },
      { name: 'action_confirm', label: 'Confirm & close with rating', roles: ['CS'], states: ['resolved'],
        fields: [f('rating', 'Customer rating (1-5)', 'number', { default: 5, required: true }),
          f('confirmed', 'Confirmed by customer', 'checkbox', { default: true }),
          f('note', 'Rating comment', 'text')] },
      { name: 'action_auto_close', label: 'Auto-close (after 3 days)', roles: ['CS', 'OPS', 'SUP'], states: ['resolved'],
        hint: 'PAR-052: only after 3 days with no customer response. Leave "as of" blank to use the current time.',
        fields: [f('now', 'As of (simulate clock, optional)', 'datetime')] },
      { name: 'action_reopen', label: 'Reopen ticket', roles: ['CS', 'SUP'], states: ['resolved', 'closed'],
        fields: [f('reason', 'Reopen reason', 'textarea', { required: true })] },
      { name: 'action_escalate', label: 'Escalate', roles: ['SUP', 'OPS', 'CS'], states: ['open', 'assigned', 'in_progress', 'pending_customer', 'escalated', 'reopened'],
        fields: [f('reason', 'Escalation reason', 'textarea'), f('level', 'Level (1=Supervisor, 3=Manager)', 'number', { default: 1 })] },
      { name: 'action_check_sla', label: 'Check SLA escalation', roles: ['CS', 'SUP', 'OPS', 'TECH'], states: ['open', 'assigned', 'in_progress', 'escalated', 'reopened'],
        hint: 'Evaluates the 50% / 100% / 150% ladder against the TAT due timestamp.',
        fields: [f('now', 'As of (simulate clock, optional)', 'datetime')] },
      { name: 'action_cancel', label: 'Cancel ticket', roles: ['CS', 'SUP'], states: ['open', 'assigned', 'in_progress', 'pending_customer', 'resolved', 'escalated', 'reopened'],
        btn: 'btn-danger', fields: [f('reason', 'Cancellation reason', 'textarea')] },
    ],

    'padcare.field.day': [
      { name: 'action_publish_route', label: 'Publish route', roles: ['OPS', 'SUP'], states: ['planning'], noFields: true },
      { name: 'action_load_handover', label: 'Daily load handover', roles: ['WHS', 'SUP'], states: ['route_published'],
        hint: 'S3: pick per stop, issue PPE, verify accessories pre-departure and acknowledge the load before departure.',
        fields: [f('challan_no', 'Delivery challan no.', 'text', { from: 'challan_no', required: true }),
          f('ppe_issued', 'PPE issued', 'checkbox', { default: true }),
          f('accessories_checked', 'Accessories checked pre-departure', 'checkbox', { default: true }),
          f('load_ack', 'Load acknowledged', 'checkbox', { default: true }),
          f('invoice_copy_attached', 'Invoice copy attached', 'checkbox', {}),
          f('liner_qty', 'Loaded liners', 'number', { from: 'loaded_liner_qty' }),
          f('pad_qty', 'Loaded pads', 'number', { from: 'loaded_pad_qty' }),
          f('accessory_qty', 'Loaded accessories', 'number', { from: 'loaded_accessory_qty' }),
          f('buffer_qty', 'Loaded buffer', 'number', { from: 'loaded_buffer_qty' }),
          f('invoice_exception_reason', 'Invoice copy exception reason', 'text', { help: 'Only a Supervisor can override a missing invoice copy.' })] },
      { name: 'action_depart', label: 'Depart to field', roles: ['TECH', 'SUP'], states: ['loaded'], noFields: true },
      { name: 'action_start_closing', label: 'Start closing (EOD)', roles: ['TECH', 'SUP', 'OPS'], states: ['in_field'], noFields: true },
      { name: 'action_close', label: 'Close field day', roles: ['SUP', 'OPS'], states: ['closing'],
        hint: 'S8: every stop must be completed with a complete service card or marked missed with a reason and reschedule date. Consumed + returned must equal loaded.',
        fields: [f('consumed_qty', 'Consumed quantity', 'number', { from: 'consumed_qty' }),
          f('returned_qty', 'Returned quantity', 'number', { from: 'returned_qty' }),
          f('notes', 'Close notes', 'textarea', { from: 'close_notes' })] },
    ],

    'padcare.field.stop': [
      { name: 'action_start', label: 'Start stop', roles: ['TECH', 'SUP'], states: ['planned'], noFields: true,
        when: function (r) { return r.status === 'planned'; } },
      { name: 'action_mark_missed', label: 'Mark missed', roles: ['TECH', 'SUP', 'OPS'], states: ['planned', 'in_progress'],
        when: function (r) { return r.status === 'planned' || r.status === 'in_progress'; },
        fields: [f('reason_code', 'Missed-site reason code', 'select', { options: MISSED_OPTIONS, default: 'site_closed', required: true }),
          f('notes', 'Notes', 'textarea'),
          f('reschedule_date', 'Reschedule date', 'date', { default: function () { return addDays(todayIso(), 2); } })] },
      { name: 'action_reopen', label: 'Re-open missed stop', roles: ['SUP', 'OPS'],
        when: function (r) { return r.status === 'missed'; }, noFields: true },
    ],

    'padcare.service.card': [
      { name: 'action_validate', label: 'Complete service card', roles: ['TECH', 'SUP', 'OPS'],
        when: function (r) { return !r.complete; }, noFields: true,
        hint: 'PAR-911: proof photo, asset inspection and client signature or named SPOC are mandatory before the visit can close.' },
    ],

    'padcare.waste.bag': [
      { name: 'action_weigh', label: 'Weigh bag (Pashan warehouse)', roles: ['WHS', 'SUP'],
        when: function (r) { return !r.weighed_at_warehouse && !r.mixed_rejected; },
        fields: [f('weight_kg', 'Weighed weight (kg)', 'number', { from: 'weight_kg', required: true }),
          f('estimated', 'Scale unavailable - mark estimated', 'checkbox', { from: 'estimated' })] },
      { name: 'action_reject_mixed', label: 'Reject mixed bag', roles: ['WHS', 'SUP'],
        when: function (r) { return !r.mixed_rejected; }, btn: 'btn-danger',
        fields: [f('reason', 'Rejection reason', 'textarea', { required: true })] },
    ],

    'padcare.field.beat': [
      { name: 'action_publish', label: 'Publish beat', roles: ['OPS', 'SUP'], states: ['draft'], noFields: true },
      { name: 'action_lock', label: 'Lock beat (previous-day cut-off)', roles: ['OPS'], states: ['published'], noFields: true },
      { name: 'action_log_deviation', label: 'Log post-lock deviation', roles: ['OPS', 'SUP'], states: ['locked'],
        fields: [f('note', 'Deviation note', 'textarea', { required: true })] },
    ],

    'padcare.trip.log': [
      { name: 'action_end', label: 'End trip', roles: ['TECH', 'SUP', 'OPS'],
        when: function (r) { return !r.end_at; },
        fields: [f('end_at', 'Trip end', 'datetime', { default: function () { return new Date().toISOString().slice(0, 16); } }),
          f('distance_km', 'Distance (km)', 'number', { from: 'distance_km' }),
          f('fare', 'Fare (Rs)', 'number', { from: 'fare' }),
          f('fuel_cost', 'Fuel cost (Rs)', 'number', { from: 'fuel_cost' }),
          f('receipt_attached', 'Receipt attached', 'checkbox', { from: 'receipt_attached', default: true }),
          f('notes', 'Notes', 'textarea', { from: 'notes' })] },
      { name: 'action_flag_no_receipt', label: 'Flag missing receipt', roles: ['TECH', 'SUP', 'OPS', 'WHS'],
        when: function (r) { return !r.receipt_flagged; },
        fields: [f('note', 'Note', 'text')] },
    ],
  };

  F.defsFor = function (model, rec) {
    var defs = F.DEFS[model] || [];
    var state = rec && rec.state !== undefined ? rec.state : (rec && rec.status);
    var out = [];
    defs.forEach(function (d) {
      if (!can(d.roles)) return;
      if (d.states && d.states.indexOf(state) < 0) return;
      if (d.when) { try { if (!d.when(rec || {})) return; } catch (e) { return; } }
      out.push(d);
    });
    return out;
  };
  F.findDef = function (model, name) {
    return (F.DEFS[model] || []).find(function (d) { return d.name === name; }) || null;
  };
  F.nextAction = function (model, rec) {
    var defs = F.defsFor(model, rec);
    return defs.length ? defs[0] : null;
  };

  function fmtRawValue(v) {
    if (v === false || v === null || v === undefined) return '';
    if (Array.isArray(v)) return v[1] !== undefined ? v[1] : (v[0] !== undefined ? v[0] : '');
    return String(v);
  }

  /* ======================================================================
   * Action dialog
   * ====================================================================== */
  F.openAction = function (opts) {
    var def = opts.def, record = opts.record || {}, model = opts.model, id = opts.id;
    if (!def) return;
    if (def.noFields) {
      var run = function (vals) {
        return PC.api.callIds(model, [id], def.name, [], vals || {}).then(function (res) {
          PC.toast(def.label + ' — done', 'good');
          if (opts.onDone) opts.onDone(res); else F.afterChange(model, id);
          return res;
        });
      };
      if (def.btn === 'btn-danger') {
        PC.confirm(def.label + '?', def.hint || 'This action cannot be undone.', def.label, { danger: true }).then(function (ok) {
          if (ok) run().catch(function (e) { PC.showError(e, def.label); });
        });
        return;
      }
      run().catch(function (e) { PC.showError(e, def.label); });
      return;
    }
    var wrap = document.createElement('div');
    wrap.className = 'fos_dlg';
    var html = '';
    if (def.hint) html += '<div class="fos_dlg_hint">' + esc(def.hint) + '</div>';
    html += '<div class="fos_dlg_grid">';
    def.fields.forEach(function (fd) { html += fieldHtml(fd, record); });
    html += '</div>';
    wrap.innerHTML = html;
    // async m2o options
    def.fields.forEach(function (fd) {
      if (fd.type !== 'm2o') return;
      var sel = wrap.querySelector('#fos_f_' + fd.name);
      if (!sel) return;
      var rel = fd.rel;
      var currentId = idOf(record[fd.from || fd.name]);
      PC.api.nameSearch(rel, '', [], 200).then(function (res) {
        var seen = {};
        (res || []).forEach(function (p) {
          if (seen[p[0]]) return; seen[p[0]] = 1;
          var o = document.createElement('option'); o.value = p[0]; o.textContent = p[1]; sel.appendChild(o);
        });
        if (currentId) sel.value = String(currentId);
      }).catch(function () { /* leave empty */ });
    });
    PC.modal({
      title: def.label,
      width: 660,
      body: wrap,
      buttons: [
        { label: 'Cancel', class: 'btn-secondary' },
        { label: def.label, class: def.btn || 'btn-primary', onClick: async function () {
          var vals = collect(def, wrap);
          var res = await PC.api.callIds(model, [id], def.name, [], vals);
          PC.toast(def.label + ' — done', 'good');
          if (opts.onDone) opts.onDone(res); else F.afterChange(model, id);
          return true;
        } },
      ],
    });
  };

  function fieldHtml(fd, record) {
    var srcKey = fd.from || fd.name;
    var raw = record[srcKey];
    var val = raw;
    if (val === undefined || val === null || val === false) {
      if (typeof fd.default === 'function') val = fd.default(record);
      else if (fd.default !== undefined) val = fd.default;
      else val = fd.type === 'checkbox' ? false : '';
    }
    var cls = fd.type === 'textarea' ? 'fos_dlg_row fos_dlg_wide' : 'fos_dlg_row';
    var req = fd.required ? ' <span class="fos_req">*</span>' : '';
    var t = '<label class="' + cls + '" for="fos_f_' + fd.name + '"><span class="fos_lbl">' + esc(fd.label) + req + '</span>';
    if (fd.type === 'checkbox') {
      t += '<span class="fos_chk"><input type="checkbox" id="fos_f_' + fd.name + '"' + (val ? ' checked' : '') + '><em>' + esc(fd.help || 'Tick to confirm') + '</em></span>';
    } else if (fd.type === 'select') {
      t += '<select id="fos_f_' + fd.name + '">';
      (fd.options || []).forEach(function (o) {
        t += '<option value="' + esc(o[0]) + '"' + (String(val) === String(o[0]) ? ' selected' : '') + '>' + esc(o[1]) + '</option>';
      });
      t += '</select>';
    } else if (fd.type === 'textarea') {
      t += '<textarea id="fos_f_' + fd.name + '" rows="2" placeholder="' + esc(fd.placeholder || '') + '">' + esc(val === false ? '' : val) + '</textarea>';
    } else if (fd.type === 'm2o') {
      t += '<select id="fos_f_' + fd.name + '"><option value="">— Select —</option></select>';
      if (Array.isArray(raw) && raw[0]) {
        // keep current label visible until options load
        t = t.replace('<option value="">— Select —</option>', '<option value="' + esc(raw[0]) + '" selected>' + esc(raw[1]) + '</option><option value="">— Select —</option>');
      }
    } else if (fd.type === 'number') {
      var nv = (val === '' || val === undefined || val === null) ? '' : val;
      t += '<input type="number" step="any" id="fos_f_' + fd.name + '" value="' + esc(nv) + '" placeholder="' + esc(fd.placeholder || '') + '">';
    } else if (fd.type === 'date') {
      t += '<input type="date" id="fos_f_' + fd.name + '" value="' + esc(typeof val === 'string' ? val.slice(0, 10) : '') + '">';
    } else if (fd.type === 'datetime') {
      t += '<input type="datetime-local" id="fos_f_' + fd.name + '" value="' + esc(typeof val === 'string' ? val.slice(0, 16).replace(' ', 'T') : '') + '">';
    } else {
      t += '<input type="text" id="fos_f_' + fd.name + '" value="' + esc(val === false ? '' : val) + '" placeholder="' + esc(fd.placeholder || '') + '">';
    }
    t += '</label>';
    if (fd.help && fd.type !== 'checkbox') t += '<div class="fos_help">' + esc(fd.help) + '</div>';
    return t;
  }

  function collect(def, wrap) {
    var vals = {};
    def.fields.forEach(function (fd) {
      var el = wrap.querySelector('#fos_f_' + fd.name);
      if (!el) { vals[fd.name] = fd.type === 'checkbox' ? false : ''; return; }
      if (fd.type === 'checkbox') vals[fd.name] = !!el.checked;
      else if (fd.type === 'number') vals[fd.name] = el.value === '' ? '' : Number(el.value);
      else if (fd.type === 'm2o') vals[fd.name] = el.value ? parseInt(el.value, 10) : null;
      else vals[fd.name] = el.value;
    });
    return vals;
  }

  F.runAction = function (model, id, record, actionName, onDone) {
    var def = F.findDef(model, actionName);
    if (!def) { PC.toast('Unknown FieldOS action: ' + actionName, 'warn'); return; }
    F.openAction({ model: model, id: id, record: record || {}, def: def, onDone: onDone });
  };

  F.afterChange = async function (model, id) {
    var fv = PC.currentForm;
    if (fv && fv.model === model && Number(fv.resId) === Number(id)) {
      await fv.reloadRecord();
      if (fv.chatter) fv.chatter.reload();
    } else {
      var f = document.querySelector('.fos_page[data-reload="1"]');
      if (f && f._pcReload) { try { await f._pcReload(); } catch (e) { /* ignore */ } }
    }
  };

  /* ======================================================================
   * Form widget: <pc-workflow/>
   * ====================================================================== */
  PC.formWidgets = PC.formWidgets || {};
  PC.formWidgets['pc-workflow'] = function (ctx) {
    var holder = ctx.holder, form = ctx.form, model = ctx.model;
    holder.classList.add('fos_wf');
    var lastKey = null;
    function render() {
      var rec = form.record || {};
      var key = JSON.stringify([rec.state, rec.status, rec.complete, rec.id, rec.approval, rec.worth || '', rec.assigned_technician_id, rec.technician_id, rec.invoice_required, rec.invoice_exception_approved, rec.gate_pass_required, rec.gate_pass_status, rec.survey_done, rec.reservation_active, rec.installation || 0, rec.installed_qty, rec.installed_qty, rec.proof_captured || 0, rec.installed || 0, rec.installed_qty, rec.proof_photo_site, rec.installed_qty, rec.unlinked_flag, rec.unlinked_accepted, rec.weighed_at_warehouse, rec.mixed_rejected, rec.low_rating_followup_due, rec.end_at, rec.receipt_flagged, rec.paid || 0, rec.stop_minutes, rec.labels || 0, rec.last_state || '']);
      // simpler & safer: include every action-relevant field
      key = JSON.stringify(defRelevant(rec));
      if (key === lastKey) return;
      lastKey = key;
      if (form.isNew || !form.resId) {
        holder.innerHTML = '<div class="fos_wf_head"><b>FieldOS workflow</b><span class="small muted">Save the record first to run workflow actions.</span></div>';
        return;
      }
      var defs = F.defsFor(model, rec);
      var html = '<div class="fos_wf_head"><b>FieldOS workflow</b><span class="small muted">' + (defs.length ? 'Guided actions enforce the FRD stage gates for this record.' : 'No workflow action is available at this state for your role.') + '</span></div>';
      if (defs.length) {
        html += '<div class="fos_wf_btns">';
        defs.forEach(function (d, i) {
          html += '<button type="button" class="btn btn-sm ' + (i === 0 ? (d.btn || 'btn-primary') : 'btn-secondary') + '" data-fos-act="' + esc(d.name) + '" data-fos-idx="' + i + '">' + esc(d.label) + '</button>';
        });
        html += '</div>';
      }
      holder.innerHTML = html;
      Array.prototype.forEach.call(holder.querySelectorAll('[data-fos-act]'), function (btn) {
        btn.addEventListener('click', function () {
          var idx = parseInt(btn.getAttribute('data-fos-idx'), 10);
          F.openAction({ model: model, id: form.resId, record: form.record || {}, def: defs[idx], onDone: async function (res) {
            await form.reloadRecord();
            if (form.chatter) form.chatter.reload();
            if (res && typeof res === 'object' && res.message) PC.toast(res.message, 'good');
          } });
        });
      });
    }
    function defRelevant(rec) {
      var o = {};
      Object.keys(rec).forEach(function (k) {
        var v = rec[k];
        if (v === null || v === undefined) o[k] = v;
        else if (typeof v !== 'object') o[k] = v;
        else if (Array.isArray(v)) o[k] = v.length > 2 ? v.length : v;
        else o[k] = 1;
      });
      return o;
    }
    holder._pcRefresh = render;
    holder._pcReload = render;
    // initial render waits until the form has loaded the record
    render();
  };

  /* ======================================================================
   * Shared page helpers
   * ====================================================================== */
  function goList(model, domain, title) {
    if (PC.openAdhocList) PC.openAdhocList(model, domain || [], title || 'Records');
  }
  function safeOpen(model, id) { if (id) PC.openRecord(model, id); }
  function row(html, attrs) { return '<div class="fos_row"' + (attrs || '') + '>' + html + '</div>'; }
  function actionButtons(model, rec, max) {
    var defs = F.defsFor(model, rec).slice(0, max || 2);
    if (!defs.length) return '';
    var out = '<div class="fos_row_acts">';
    defs.forEach(function (d, i) {
      out += '<button type="button" class="btn btn-sm ' + (i === 0 ? 'btn-primary' : 'btn-secondary') + '" data-fos-run="' + esc(model) + '" data-fos-id="' + rec.id + '" data-fos-action="' + esc(d.name) + '">' + esc(d.label) + '</button>';
    });
    return out + '</div>';
  }
  function bindRowActions(root, recordsByModel, reload) {
    Array.prototype.forEach.call(root.querySelectorAll('[data-fos-run]'), function (btn) {
      if (btn._fosBound) return; btn._fosBound = true;
      btn.addEventListener('click', function (ev) {
        ev.stopPropagation();
        var model = btn.getAttribute('data-fos-run'), id = parseInt(btn.getAttribute('data-fos-id'), 10);
        var list = recordsByModel[model] || [];
        var rec = list.find(function (r) { return r.id === id; }) || {};
        var def = F.findDef(model, btn.getAttribute('data-fos-action'));
        F.openAction({ model: model, id: id, record: rec, def: def, onDone: function () { if (reload) reload(); } });
      });
    });
    Array.prototype.forEach.call(root.querySelectorAll('[data-fos-open]'), function (el) {
      if (el._fosBound) return; el._fosBound = true;
      el.addEventListener('click', function (ev) {
        if (ev.target && ev.target.closest && ev.target.closest('[data-fos-run]')) return;
        safeOpen(el.getAttribute('data-fos-open'), parseInt(el.getAttribute('data-fos-id'), 10));
      });
    });
  }

  /* ======================================================================
   * Client action: pc_fieldos
   * ====================================================================== */
  PC.clientActions['pc_fieldos'] = async function (root, params, action) {
    var page = (params && params.page) || 'dashboard';
    var PAGES = {
      dashboard: { title: 'FieldOS Workspace', sub: 'Field operations control tower for the Pune hub — installations, service tickets and daily field work at a glance.', action: 'padcareone.action_fieldos' },
      calendar: { title: 'Service Calendar', sub: 'Installations, field days, beat plans and ticket TAT due dates across the week.', action: 'padcareone.action_fieldos_calendar' },
      myday: { title: 'My Day', sub: 'Today’s route, stops, service cards and assigned work — built for technicians in the field.', action: 'padcareone.action_fieldos_myday', roles: ['TECH', 'SUP', 'OPS'] },
      trackers: { title: 'Field Trackers & Audit', sub: 'TAT/SLA ladder, proof verification queue, beat coverage gaps, waste reconciliation and receipt flags.', action: 'padcareone.action_fieldos_trackers' },
    };
    if (!PAGES[page]) page = 'dashboard';
    var acts = (PC.session && PC.session.actions) || {};
    root.innerHTML = '';
    var wrap = PC.h('div', 'pc_fos o_content_anim');
    root.appendChild(wrap);
    var tabs = ['dashboard', 'calendar', 'myday', 'trackers'].filter(function (k) {
      if (!PAGES[k].action || !acts[PAGES[k].action]) return false;
      if (PAGES[k].roles && !can(PAGES[k].roles)) return false;
      return true;
    });
    var tabsHtml = '<div class="fos_tabs" role="tablist">';
    tabs.forEach(function (k) {
      tabsHtml += '<button type="button" class="fos_tab' + (k === page ? ' active' : '') + '" data-fos-page="' + k + '">' + esc(PAGES[k].title) + '</button>';
    });
    tabsHtml += '</div>';
    wrap.innerHTML =
      '<div class="fos_head"><div><div class="fos_eyebrow">FieldOS · PadCareOne Field Operations</div><h2>' + esc(PAGES[page].title) + '</h2><p>' + esc(PAGES[page].sub) + '</p></div>' +
      '<div class="fos_head_side"><span class="fos_hub">Pune Hub · ' + esc(PC.fmtDate(todayIso())) + '</span><button type="button" class="btn btn-secondary btn-sm" id="fos_refresh">↻ Refresh</button></div></div>' +
      tabsHtml + '<div id="fos_body" class="fos_body"><div class="pc_card muted">Loading FieldOS…</div></div>';
    var body = wrap.querySelector('#fos_body');
    Array.prototype.forEach.call(wrap.querySelectorAll('[data-fos-page]'), function (b) {
      b.addEventListener('click', function () {
        var k = b.getAttribute('data-fos-page');
        if (k === page) return;
        if (acts[PAGES[k].action]) PC.openAction(PAGES[k].action);
      });
    });
    var reloadFn = null;
    wrap.querySelector('#fos_refresh').addEventListener('click', function () { if (reloadFn) reloadFn(); });
    try {
      if (page === 'dashboard') reloadFn = await renderDashboard(body);
      else if (page === 'calendar') reloadFn = await renderCalendar(body);
      else if (page === 'myday') reloadFn = await renderMyDay(body);
      else reloadFn = await renderTrackers(body);
    } catch (e) {
      if (PC._handleAuthError && PC._handleAuthError(e, e && e.status)) return;
      body.innerHTML = '<div class="pc_card"><h3>Unable to load this screen</h3><div class="pc_note pc_note_danger"><span>✕</span><div>' + esc(PC.errText(e)) + '</div></div></div>';
    }
  };

  /* ======================================================================
   * Dashboard
   * ====================================================================== */
  async function renderDashboard(body) {
    var acts = (PC.session && PC.session.actions) || {};
    var fields_inst = ['id', 'name', 'site_name', 'state', 'install_date', 'required_date', 'technician_id', 'customer_id', 'sale_order_id', 'reservation_active', 'required_qty', 'reserved_qty', 'reserved_serials', 'reservation_valid_till', 'shortage_flag', 'shortage_reason', 'invoice_required', 'invoice_exception_approved', 'survey_done', 'extra_locations', 'survey_estimated_minutes', 'gate_pass_required', 'gate_pass_status', 'challan_no', 'challan_serials', 'route_date', 'route_sequence', 'route_eta', 'stop_minutes', 'agreed_position', 'installed_qty', 'installed_serials', 'client_signature', 'proof_timestamp', 'geo_distance_m', 'geo_flagged', 'status', 'defer_new_date', 'remarks', 'contact_person'];
    var fields_tkt = ['id', 'name', 'site_name', 'customer_id', 'category', 'queue', 'state', 'priority', 'due_on', 'tat_status', 'escalation_level', 'owner_id', 'assigned_technician_id', 'unlinked_flag', 'unlinked_accepted', 'rating', 'low_rating_followup_due', 'assignment_mode', 'description', 'asset_ref', 'invoice_ref', 'requester_verified'];
    var fields_day = ['id', 'name', 'day_date', 'state', 'technician_id', 'vehicle_id', 'challan_no', 'planned_stops', 'completed_stops', 'missed_stops', 'billable_stops', 'invoice_required', 'invoice_copy_attached', 'loaded_liner_qty', 'loaded_pad_qty', 'loaded_accessory_qty', 'loaded_buffer_qty', 'consumed_qty', 'returned_qty', 'load_ack', 'close_notes'];
    var defs = [
      { key: 'inst_active', label: 'Active installations', sub: 'Not yet completed / cancelled', model: 'padcare.installation', domain: [['state', 'not in', ['completed', 'cancelled']]], title: 'Active Installations', cls: 'fos_k_blue' },
      { key: 'proof', label: 'Proof awaiting verification', sub: 'OPS verification gate (S9)', model: 'padcare.installation', domain: [['state', '=', 'proof_captured']], title: 'Proof Verification Queue', cls: 'fos_k_amber' },
      { key: 'tickets', label: 'Open service tickets', sub: 'Not closed or cancelled', model: 'padcare.service.ticket', domain: [['state', 'not in', ['closed', 'cancelled']]], title: 'Open Service Tickets', cls: 'fos_k_teal' },
      { key: 'breach', label: 'TAT breached', sub: 'Escalated at 100% of TAT', model: 'padcare.service.ticket', domain: [['tat_status', '=', 'tat_breached'], ['state', 'not in', ['closed', 'cancelled']]], title: 'TAT Breached Tickets', cls: 'fos_k_red' },
      { key: 'days', label: 'Field days in progress', sub: 'Planning through Closing', model: 'padcare.field.day', domain: [['state', 'not in', ['closed', 'closed_with_exceptions']]], title: 'Active Field Days', cls: 'fos_k_blue' },
      { key: 'reserve', label: 'Awaiting reservation / on hold', sub: 'Stock reservation pending (S1)', model: 'padcare.installation', domain: [['state', 'in', ['draft', 'on_hold']]], title: 'Installations Awaiting Stock Reservation', cls: 'fos_k_amber' },
      { key: 'unlinked', label: 'Unlinked tickets (KAM review)', sub: 'Cannot close until linked or accepted', model: 'padcare.service.ticket', domain: [['unlinked_flag', '=', true], ['unlinked_accepted', '=', false], ['state', 'not in', ['closed', 'cancelled']]], title: 'Unlinked Tickets - KAM Review', cls: 'fos_k_amber' },
      { key: 'weigh', label: 'Bags awaiting weighing', sub: 'Pashan warehouse intake (S7)', model: 'padcare.waste.bag', domain: [['weighed_at_warehouse', '=', false], ['mixed_rejected', '=', false]], title: 'Waste Bags Awaiting Weighing', cls: 'fos_k_teal' },
    ];
    var results = await Promise.allSettled(defs.map(function (d) { return PC.api.searchCount(d.model, d.domain); }));
    var pInst = PC.api.searchRead('padcare.installation', [['state', 'not in', ['completed', 'cancelled']]], fields_inst, { order: 'install_date asc, id desc', limit: 60 });
    var pTkt = PC.api.searchRead('padcare.service.ticket', [['state', 'not in', ['closed', 'cancelled']]], fields_tkt, { order: 'due_on asc, id desc', limit: 80 });
    var pDay = PC.api.searchRead('padcare.field.day', [['state', 'not in', ['closed', 'closed_with_exceptions']]], fields_day, { order: 'day_date asc, id desc', limit: 30 });
    var pGap = PC.callKw('padcare.field.beat', 'coverage_gaps', [], {});
    var lists = await Promise.allSettled([pInst, pTkt, pDay, pGap]);
    var inst = lists[0].status === 'fulfilled' ? (lists[0].value || []) : [];
    var tkts = lists[1].status === 'fulfilled' ? (lists[1].value || []) : [];
    var days = lists[2].status === 'fulfilled' ? (lists[2].value || []) : [];
    var gaps = lists[3].status === 'fulfilled' ? (lists[3].value || []) : [];
    var records = { 'padcare.installation': inst, 'padcare.service.ticket': tkts, 'padcare.field.day': days };

    var kHtml = '';
    defs.forEach(function (d, i) {
      var v = results[i].status === 'fulfilled' ? results[i].value : '—';
      kHtml += '<button type="button" class="fos_kpi ' + d.cls + '" data-fos-kpi="' + d.key + '"><span class="k_label">' + esc(d.label) + '</span><span class="k_value">' + esc(String(v)) + '</span><span class="k_sub">' + esc(d.sub) + '</span></button>';
    });
    // Coverage gap KPI
    var gapErr = lists[3].status !== 'fulfilled';
    kHtml += '<button type="button" class="fos_kpi ' + (gaps.length ? 'fos_k_red' : 'fos_k_green') + '" data-fos-gap="1"><span class="k_label">Beat coverage gaps</span><span class="k_value">' + (gapErr ? '—' : gaps.length) + '</span><span class="k_sub">Active sites not in any beat (not billable)</span></button>';

    // ---- Needs your action -------------------------------------------------
    var queue = [];
    inst.forEach(function (r) { var d = F.nextAction('padcare.installation', r); if (d) queue.push({ model: 'padcare.installation', rec: r, def: d, title: m2o(r.site_name || r.customer_id, r.name), sub: r.name + ' · ' + (r.install_date ? 'Install ' + PC.fmtDate(r.install_date) : 'No install date') + (r.technician_id ? ' · ' + m2o(r.technician_id) : ''), state: r.state, stateLabel: r.state === 'draft' ? 'Reservation Pending' : null }); });
    tkts.forEach(function (r) { var d = F.nextAction('padcare.service.ticket', r); if (d) queue.push({ model: 'padcare.service.ticket', rec: r, def: d, title: m2o(r.site_name || r.customer_id, r.name), sub: r.name + ' · ' + String(r.category || '').replace(/_/g, ' ') + ' · due ' + PC.fmtDateTime(r.due_on) + (r.tat_status === 'tat_breached' ? ' · TAT BREACHED' : ''), state: r.state, stateLabel: null }); });
    days.forEach(function (r) { var d = F.nextAction('padcare.field.day', r); if (d) queue.push({ model: 'padcare.field.day', rec: r, def: d, title: (r.name || 'Field Day') + ' · ' + PC.fmtDate(r.day_date), sub: m2o(r.technician_id, 'Unassigned') + ' · ' + (r.completed_stops || 0) + '/' + (r.planned_stops || 0) + ' stops done' + (r.missed_stops ? ' · ' + r.missed_stops + ' missed' : ''), state: r.state, stateLabel: null }); });

    var queueHtml = '';
    if (!queue.length) queueHtml = '<div class="fos_empty">✓ Nothing needs your action right now. Open a list below to browse records.</div>';
    else {
      queue.slice(0, 14).forEach(function (q) {
        queueHtml += '<div class="fos_row" data-fos-open="' + q.model + '" data-fos-id="' + q.rec.id + '" style="cursor:pointer">' +
          '<div class="fos_row_main"><div class="fos_row_title">' + esc(q.title) + ' ' + F.badge(q.state, q.stateLabel) + '</div><div class="fos_row_sub">' + esc(q.sub) + '</div></div>' +
          '<div class="fos_row_acts"><button type="button" class="btn btn-sm btn-primary" data-fos-run="' + q.model + '" data-fos-id="' + q.rec.id + '" data-fos-action="' + esc(q.def.name) + '">' + esc(q.def.label) + '</button>' +
          '<button type="button" class="btn btn-sm btn-secondary" data-fos-open="' + q.model + '" data-fos-id="' + q.rec.id + '">Open</button></div></div>';
      });
      if (queue.length > 14) queueHtml += '<div class="fos_more">+' + (queue.length - 14) + ' more — open the record lists below.</div>';
    }

    // ---- Today at a glance ------------------------------------------------
    var today = todayIso();
    var todayItems = [];
    inst.forEach(function (r) { if (String(r.install_date || '').slice(0, 10) === today) todayItems.push({ when: 'Installation today', label: m2o(r.site_name || r.customer_id, r.name), state: r.state, model: 'padcare.installation', id: r.id }); });
    days.forEach(function (r) { if (String(r.day_date || '').slice(0, 10) === today) todayItems.push({ when: 'Field day today', label: (r.name || 'Field Day') + ' · ' + m2o(r.technician_id, 'Unassigned'), state: r.state, model: 'padcare.field.day', id: r.id }); });
    tkts.forEach(function (r) { if (r.due_on && String(r.due_on).slice(0, 10) <= addDays(today, 1) && r.due_on) todayItems.push({ when: 'Ticket due', label: (r.name || '') + ' · ' + m2o(r.site_name || r.customer_id) + ' · ' + PC.fmtDateTime(r.due_on), state: r.tat_status === 'tat_breached' ? 'tat_breached' : r.state, model: 'padcare.service.ticket', id: r.id }); });
    var todayHtml = todayItems.length ? todayItems.map(function (it) {
      return '<div class="fos_row fos_row_sm" data-fos-open="' + it.model + '" data-fos-id="' + it.id + '" style="cursor:pointer"><div class="fos_row_main"><div class="fos_row_title">' + esc(it.label) + '</div><div class="fos_row_sub">' + esc(it.when) + '</div></div>' + F.badge(it.state, it.state === 'draft' ? 'Reservation Pending' : null) + '</div>';
    }).join('') : '<div class="fos_empty">No installations, field days or ticket due dates for today.</div>';

    // ---- Quick links ------------------------------------------------------
    var links = [
      ['padcareone.action_installations', 'Installations', '🏗'], ['padcareone.action_service_tickets', 'Service Tickets', '🎫'],
      ['padcareone.action_field_days', 'Field Days', '🚐'], ['padcareone.action_field_stops', 'Field Stops', '📍'],
      ['padcareone.action_service_cards', 'Service Cards', '🧾'], ['padcareone.action_field_beats', 'Beat Plans', '🗺'],
      ['padcareone.action_field_technicians', 'Technicians', '🧑‍🔧'], ['padcareone.action_field_vehicles', 'Vehicles', '🛵'],
      ['padcareone.action_waste_bags', 'Waste Bags', '⚖'], ['padcareone.action_trip_logs', 'Trip Logs', '⛽'],
    ].filter(function (l) { return !!acts[l[0]]; });
    var quickHtml = links.map(function (l) { return '<button type="button" class="fos_link" data-fos-link="' + l[0] + '"><span>' + l[2] + '</span>' + esc(l[1]) + '</button>'; }).join('');

    body.innerHTML =
      '<div class="fos_kpis">' + kHtml + '</div>' +
      '<div class="fos_grid2">' +
        '<div class="pc_card fos_card"><h3>Needs your action <span class="badge badge-info">' + queue.length + '</span></h3><div class="fos_rows">' + queueHtml + '</div></div>' +
        '<div><div class="pc_card fos_card"><h3>Today &amp; next up</h3><div class="fos_rows">' + todayHtml + '</div></div>' +
        '<div class="pc_card fos_card" style="margin-top:14px"><h3>FieldOS registers</h3><div class="fos_links">' + quickHtml + '</div></div></div>' +
      '</div>';

    Array.prototype.forEach.call(body.querySelectorAll('[data-fos-kpi]'), function (b) {
      b.addEventListener('click', function () {
        var k = b.getAttribute('data-fos-kpi');
        var d = defs.find(function (x) { return x.key === k; });
        if (d) goList(d.model, d.domain, d.title);
      });
    });
    var gapBtn = body.querySelector('[data-fos-gap]');
    if (gapBtn) gapBtn.addEventListener('click', function () { goList('padcare.customer', [['active', '=', true]], 'Customers (Coverage check)'); });
    Array.prototype.forEach.call(body.querySelectorAll('[data-fos-link]'), function (b) {
      b.addEventListener('click', function () { PC.openAction(b.getAttribute('data-fos-link')); });
    });
    bindRowActions(body, records, reload);
    async function reload() { await renderDashboard(body); }
    return reload;
  }

  /* ======================================================================
   * Service Calendar (week view)
   * ====================================================================== */
  async function renderCalendar(body) {
    var weekStart = null; // YYYY-MM-DD (Monday)
    function mondayOf(iso) {
      var d = new Date(iso + 'T00:00:00');
      var wd = (d.getDay() + 6) % 7;
      return addDays(iso, -wd);
    }
    var cursor = mondayOf(todayIso());
    var cache = { inst: [], days: [], beats: [], tickets: [] };

    async function fetchAll() {
      var reqs = [
        PC.api.searchRead('padcare.installation', [], ['id', 'name', 'site_name', 'state', 'install_date', 'route_date', 'technician_id', 'customer_id'], { order: 'install_date asc, id desc', limit: 400 }),
        PC.api.searchRead('padcare.field.day', [], ['id', 'name', 'day_date', 'state', 'technician_id', 'vehicle_id', 'planned_stops', 'completed_stops', 'missed_stops'], { order: 'day_date asc', limit: 400 }),
        PC.api.searchRead('padcare.field.beat', [], ['id', 'name', 'beat_date', 'state', 'zone', 'technician_id'], { order: 'beat_date asc', limit: 400 }),
        PC.api.searchRead('padcare.service.ticket', [['state', 'not in', ['closed', 'cancelled']]], ['id', 'name', 'site_name', 'state', 'category', 'due_on', 'tat_status', 'priority', 'assigned_technician_id'], { order: 'due_on asc', limit: 300 }),
      ];
      var res = await Promise.allSettled(reqs);
      cache.inst = res[0].status === 'fulfilled' ? (res[0].value || []) : [];
      cache.days = res[1].status === 'fulfilled' ? (res[1].value || []) : [];
      cache.beats = res[2].status === 'fulfilled' ? (res[2].value || []) : [];
      cache.tickets = res[3].status === 'fulfilled' ? (res[3].value || []) : [];
    }

    function eventsFor(dayIso) {
      var ev = [];
      cache.inst.forEach(function (r) { if (String(r.install_date || '').slice(0, 10) === dayIso) ev.push({ kind: 'inst', model: 'padcare.installation', id: r.id, label: 'Install · ' + m2o(r.site_name || r.customer_id, r.name), state: r.state, time: '' }); });
      cache.days.forEach(function (r) { if (String(r.day_date || '').slice(0, 10) === dayIso) ev.push({ kind: 'day', model: 'padcare.field.day', id: r.id, label: 'Field day · ' + m2o(r.technician_id, 'Unassigned'), state: r.state, time: (r.completed_stops || 0) + '/' + (r.planned_stops || 0) }); });
      cache.beats.forEach(function (r) { if (String(r.beat_date || '').slice(0, 10) === dayIso) ev.push({ kind: 'beat', model: 'padcare.field.beat', id: r.id, label: 'Beat · ' + (r.zone || r.name), state: r.state, time: '' }); });
      cache.tickets.forEach(function (r) { if (String(r.due_on || '').slice(0, 10) === dayIso) ev.push({ kind: 'ticket', model: 'padcare.service.ticket', id: r.id, label: 'TAT due · ' + (r.name || '') + ' · ' + m2o(r.site_name, ''), state: r.tat_status === 'tat_breached' ? 'tat_breached' : 'within_tat', time: String(r.due_on || '').slice(11, 16) }); });
      return ev;
    }

    function draw() {
      var days = [];
      for (var i = 0; i < 7; i++) days.push(addDays(cursor, i));
      var html = '<div class="fos_cal_bar">' +
        '<div class="fos_cal_nav"><button type="button" class="btn btn-secondary btn-sm" id="fos_cal_prev">‹ Prev week</button>' +
        '<button type="button" class="btn btn-secondary btn-sm" id="fos_cal_today">Today</button>' +
        '<button type="button" class="btn btn-secondary btn-sm" id="fos_cal_next">Next week ›</button></div>' +
        '<div class="fos_cal_range">' + esc(PC.fmtDate(days[0])) + ' – ' + esc(PC.fmtDate(days[6])) + '</div>' +
        '<div class="fos_cal_legend"><span class="fos_dot k_inst"></span>Installation <span class="fos_dot k_day"></span>Field day <span class="fos_dot k_beat"></span>Beat <span class="fos_dot k_ticket"></span>Ticket TAT due</div></div>';
      html += '<div class="fos_cal">';
      var DOW = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
      days.forEach(function (dIso, idx) {
        var ev = eventsFor(dIso);
        html += '<div class="fos_cal_col' + (dIso === todayIso() ? ' today' : '') + '"><div class="fos_cal_head"><span class="dow">' + DOW[idx] + '</span><span class="dom">' + esc(PC.fmtDate(dIso)) + '</span></div><div class="fos_cal_events">';
        if (!ev.length) html += '<div class="fos_cal_none">—</div>';
        ev.forEach(function (e) {
          html += '<button type="button" class="fos_cal_evt k_' + e.kind + '" data-fos-open="' + e.model + '" data-fos-id="' + e.id + '" title="' + esc(e.label) + '"><span class="evt_t">' + esc(e.label) + '</span>' + F.badge(e.state, e.state === 'draft' && e.kind === 'inst' ? 'Reservation Pending' : null) + '</button>';
        });
        html += '</div></div>';
      });
      html += '</div>';
      // Upcoming list
      var upcoming = [];
      ['inst', 'days', 'beats'].forEach(function (k) {
        cache[k].forEach(function (r) {
          var dt = String((k === 'inst' ? r.install_date : k === 'days' ? r.day_date : r.beat_date) || '').slice(0, 10);
          if (dt >= todayIso() && dt <= addDays(todayIso(), 10)) upcoming.push({ dt: dt, kind: k, rec: r });
        });
      });
      upcoming.sort(function (a, b) { return a.dt < b.dt ? -1 : a.dt > b.dt ? 1 : 0; });
      html += '<div class="fos_cal_upcoming"><h3>Next 10 days</h3>';
      if (!upcoming.length) html += '<div class="fos_empty">Nothing scheduled in the next 10 days.</div>';
      upcoming.forEach(function (u) {
        var r = u.rec;
        var label = u.kind === 'inst' ? ('Installation · ' + m2o(r.site_name || r.customer_id, r.name)) : u.kind === 'days' ? ('Field day · ' + (r.name || '') + ' · ' + m2o(r.technician_id, 'Unassigned')) : ('Beat plan · ' + (r.zone || r.name || ''));
        var model = u.kind === 'inst' ? 'padcare.installation' : u.kind === 'days' ? 'padcare.field.day' : 'padcare.field.beat';
        html += '<button type="button" class="fos_up_item" data-fos-open="' + model + '" data-fos-id="' + r.id + '"><span class="fos_up_date">' + esc(PC.fmtDate(u.dt)) + '</span><span class="fos_up_label">' + esc(label) + '</span>' + F.badge(r.state, r.state === 'draft' && u.kind === 'inst' ? 'Reservation Pending' : null) + '</button>';
      });
      html += '</div>';
      body.innerHTML = html;
      body.querySelector('#fos_cal_prev').addEventListener('click', function () { cursor = addDays(cursor, -7); draw(); });
      body.querySelector('#fos_cal_next').addEventListener('click', function () { cursor = addDays(cursor, 7); draw(); });
      body.querySelector('#fos_cal_today').addEventListener('click', function () { cursor = mondayOf(todayIso()); draw(); });
      bindRowActions(body, {}, null);
    }
    await fetchAll();
    draw();
    async function reload() { await fetchAll(); draw(); }
    return reload;
  }

  /* ======================================================================
   * My Day
   * ====================================================================== */
  async function renderMyDay(body) {
    var DAY_FIELDS = ['id', 'name', 'day_date', 'state', 'beat_id', 'technician_id', 'vehicle_id', 'challan_no', 'invoice_required', 'invoice_copy_attached', 'ppe_issued', 'accessories_checked', 'load_ack', 'loaded_liner_qty', 'loaded_pad_qty', 'loaded_accessory_qty', 'loaded_buffer_qty', 'consumed_qty', 'returned_qty', 'planned_stops', 'completed_stops', 'missed_stops', 'billable_stops', 'exceptions_summary', 'close_notes', 'loaded_on', 'departed_on', 'route_published_on'];
    var STOP_FIELDS = ['id', 'name', 'day_id', 'site_name', 'site_address', 'sequence', 'eta', 'planned_duration_min', 'status', 'service_mode', 'consumable_used', 'consumables_used', 'missed_reason_code', 'missed_notes', 'reschedule_date', 'service_card_id', 'ticket_id', 'billable', 'customer_id', 'arrival_at', 'departure_at'];
    var CARD_FIELDS = ['id', 'name', 'stop_id', 'complete', 'service_mode', 'proof_photo', 'client_signature', 'spoc_name', 'asset_inspected', 'asset_condition', 'consumables_used', 'visit_date'];
    var INST_FIELDS = ['id', 'name', 'site_name', 'customer_id', 'state', 'install_date', 'install_time_slot', 'technician_id', 'route_date', 'route_eta', 'challan_no', 'challan_serials', 'required_qty', 'challan_qty', 'vm_required', 'agreed_position', 'installed_qty', 'installed_serials', 'client_signature', 'reservation_active', 'survey_done', 'gate_pass_required', 'gate_pass_status', 'invoice_required', 'invoice_exception_approved', 'extra_locations', 'survey_estimated_minutes', 'defer_new_date', 'remarks'];
    var TKT_FIELDS = ['id', 'name', 'site_name', 'customer_id', 'category', 'state', 'due_on', 'tat_status', 'priority', 'assigned_technician_id', 'assignment_mode', 'description', 'queue', 'owner_id', 'asset_ref', 'invoice_ref', 'requester_verified', 'unlinked_flag', 'unlinked_accepted', 'rating'];
    var res = await Promise.allSettled([
      PC.api.searchRead('padcare.field.day', [['state', 'not in', ['closed', 'closed_with_exceptions']]], DAY_FIELDS, { order: 'day_date asc, id desc', limit: 30 }),
      PC.api.searchRead('padcare.installation', [['state', 'not in', ['completed', 'cancelled']]], INST_FIELDS, { order: 'install_date asc, id desc', limit: 40 }),
      PC.api.searchRead('padcare.service.ticket', [['state', 'not in', ['closed', 'cancelled']]], TKT_FIELDS, { order: 'due_on asc', limit: 60 }),
      PC.api.searchRead('padcare.field.stop', [], STOP_FIELDS, { order: 'day_id desc, sequence asc', limit: 300 }),
      PC.api.searchRead('padcare.service.card', [], CARD_FIELDS, { order: 'id desc', limit: 200 }),
    ]);
    var days = res[0].status === 'fulfilled' ? (res[0].value || []) : [];
    var inst = res[1].status === 'fulfilled' ? (res[1].value || []) : [];
    var tkts = res[2].status === 'fulfilled' ? (res[2].value || []) : [];
    var stops = res[3].status === 'fulfilled' ? (res[3].value || []) : [];
    var cards = res[4].status === 'fulfilled' ? (res[4].value || []) : [];
    var cardsByStop = {};
    cards.forEach(function (c) { var sid = idOf(c.stop_id); if (sid) cardsByStop[sid] = c; });
    var records = { 'padcare.field.day': days, 'padcare.installation': inst, 'padcare.service.ticket': tkts, 'padcare.field.stop': stops, 'padcare.service.card': cards };
    var today = todayIso();
    var isTech = PC.hasGroup(ROLE.TECH);
    var html = '';

    /* ---- Field days ---------------------------------------------------- */
    html += '<div class="fos_section_title">Field days <span class="badge badge-info">' + days.length + '</span></div>';
    if (!days.length) {
      html += '<div class="pc_card fos_card"><div class="fos_empty">No open field day assigned to you. ' + (PC.can('padcare.field.day', 'create') ? '<button type="button" class="btn btn-sm btn-primary" id="fos_new_day">+ New Field Day</button>' : '') + '</div></div>';
    }
    days.forEach(function (d) {
      var dStops = stops.filter(function (s) { return idOf(s.day_id) === d.id; }).sort(function (a, b) { return (a.sequence || 0) - (b.sequence || 0); });
      var dayDefs = F.defsFor('padcare.field.day', d);
      var load = Number(d.loaded_liner_qty || 0) + Number(d.loaded_pad_qty || 0) + Number(d.loaded_accessory_qty || 0) + Number(d.loaded_buffer_qty || 0);
      html += '<div class="pc_card fos_card fos_day" data-day="' + d.id + '">' +
        '<div class="fos_day_head"><div><div class="fos_day_title">' + esc(d.name || 'Field Day') + ' · ' + esc(PC.fmtDate(d.day_date)) + ' ' + F.badge(d.state) + (String(d.day_date).slice(0, 10) === today ? ' <span class="badge badge-good">Today</span>' : '') + '</div>' +
        '<div class="fos_row_sub">' + esc(m2o(d.technician_id, 'Unassigned technician')) + ' · ' + esc(m2o(d.vehicle_id, 'No vehicle')) + ' · ' + (d.completed_stops || 0) + ' completed · ' + (d.missed_stops || 0) + ' missed · ' + (d.planned_stops || 0) + ' planned' + (d.challan_no ? ' · Challan ' + esc(d.challan_no) : '') + (load ? ' · Loaded ' + load : '') + '</div></div>' +
        '<div class="fos_row_acts">' + dayDefs.map(function (dd, i) { return '<button type="button" class="btn btn-sm ' + (i === 0 ? 'btn-primary' : 'btn-secondary') + '" data-fos-run="padcare.field.day" data-fos-id="' + d.id + '" data-fos-action="' + esc(dd.name) + '">' + esc(dd.label) + '</button>'; }).join('') + '<button type="button" class="btn btn-sm btn-secondary" data-fos-open="padcare.field.day" data-fos-id="' + d.id + '">Open</button></div></div>';
      if (d.exceptions_summary) html += '<div class="fos_exc">' + esc(d.exceptions_summary).replace(/\n/g, '<br>') + '</div>';
      html += '<div class="fos_stops">';
      if (!dStops.length) html += '<div class="fos_empty">No stops planned yet. Add stops to the field day while it is in Planning.</div>';
      dStops.forEach(function (s) {
        var card = cardsByStop[s.id];
        var cardHtml = '';
        if (s.status === 'completed') cardHtml = card && card.complete ? '<span class="badge badge-good">Card ' + esc(card.name) + ' ✓</span>' : '<span class="badge badge-warn">Card pending</span>';
        else if (s.status === 'missed') cardHtml = '<span class="badge badge-bad">Missed · ' + esc(s.missed_reason_code || '') + (s.reschedule_date ? ' · reschedule ' + esc(PC.fmtDate(s.reschedule_date)) : '') + '</span>';
        var stopDefs = F.defsFor('padcare.field.stop', s);
        var btn = '';
        if (s.status === 'planned' && can(['TECH', 'SUP'])) btn += '<button type="button" class="btn btn-sm btn-primary" data-fos-run="padcare.field.stop" data-fos-id="' + s.id + '" data-fos-action="action_start">Start stop</button>';
        if (s.status === 'in_progress') btn += '<button type="button" class="btn btn-sm btn-primary" data-fos-open="padcare.service.card" data-fos-id="' + (card ? card.id : '') + '"' + (card ? '' : ' disabled') + '>' + (card ? 'Complete card' : 'Card missing') + '</button>';
        if ((s.status === 'planned' || s.status === 'in_progress') && can(['TECH', 'SUP', 'OPS'])) {
          var miss = F.findDef('padcare.field.stop', 'action_mark_missed');
          btn += '<button type="button" class="btn btn-sm btn-secondary" data-fos-run="padcare.field.stop" data-fos-id="' + s.id + '" data-fos-action="action_mark_missed">Mark missed</button>';
        }
        if (s.status === 'missed' && stopDefs.length) btn += stopDefs.map(function (sd) { return '<button type="button" class="btn btn-sm btn-secondary" data-fos-run="padcare.field.stop" data-fos-id="' + s.id + '" data-fos-action="' + esc(sd.name) + '">' + esc(sd.label) + '</button>'; }).join('');
        if (!card && s.status !== 'completed' && s.status !== 'missed' && can(['TECH', 'SUP', 'OPS'])) btn += '<button type="button" class="btn btn-sm btn-secondary" data-fos-new-card="' + s.id + '">+ Service card</button>';
        html += '<div class="fos_stop" data-stop="' + s.id + '"><div class="fos_stop_seq">' + esc(s.sequence || 0) + '</div><div class="fos_stop_main"><div class="fos_stop_title">' + esc(s.site_name) + ' ' + F.badge(s.status) + ' ' + cardHtml + '</div><div class="fos_row_sub">ETA ' + esc(s.eta || '') + ' · ' + esc(s.planned_duration_min || 30) + ' min · ' + esc(s.service_mode === 'bin_to_liner' ? 'Bin-to-Liner' : 'Bin-to-Bin') + (s.ticket_id ? ' · Ticket' : '') + (s.billable ? ' · Billable' : '') + '</div></div><div class="fos_row_acts">' + btn + '<button type="button" class="btn btn-sm btn-secondary" data-fos-open="padcare.field.stop" data-fos-id="' + s.id + '">Open</button></div></div>';
      });
      html += '</div></div>';
    });

    /* ---- Installations -------------------------------------------------- */
    var myInst = inst.filter(function (r) { return String(r.install_date || '').slice(0, 10) <= addDays(today, 2) || ['technician_assigned', 'installation_in_progress', 'proof_captured', 'verified'].indexOf(r.state) >= 0; });
    html += '<div class="fos_section_title" style="margin-top:20px">Installations <span class="badge badge-info">' + myInst.length + '</span></div><div class="pc_card fos_card"><div class="fos_rows">';
    if (!myInst.length) html += '<div class="fos_empty">No installations need your attention.</div>';
    myInst.forEach(function (r) {
      html += '<div class="fos_row" data-fos-open="padcare.installation" data-fos-id="' + r.id + '" style="cursor:pointer"><div class="fos_row_main"><div class="fos_row_title">' + esc(m2o(r.site_name || r.customer_id, r.name)) + ' ' + F.badge(r.state, r.state === 'draft' ? 'Reservation Pending' : null) + (r.geo_flagged ? ' <span class="badge badge-bad">Geotag flagged</span>' : '') + '</div><div class="fos_row_sub">' + esc(r.name || '') + ' · ' + (r.install_date ? esc(PC.fmtDate(r.install_date)) + (r.install_time_slot ? ' ' + esc(r.install_time_slot) : '') : 'Not scheduled') + ' · ' + esc(m2o(r.technician_id, 'Unassigned')) + '</div></div>' + actionButtons('padcare.installation', r, 2) + '</div>';
    });
    html += '</div></div>';

    /* ---- Tickets -------------------------------------------------------- */
    var activeTkts = tkts.filter(function (r) { return r.assigned_technician_id || r.state !== 'open'; });
    html += '<div class="fos_section_title" style="margin-top:20px">Service tickets <span class="badge badge-info">' + activeTkts.length + '</span></div><div class="pc_card fos_card"><div class="fos_rows">';
    if (!activeTkts.length) html += '<div class="fos_empty">No assigned service tickets.</div>';
    activeTkts.forEach(function (r) {
      html += '<div class="fos_row" data-fos-open="padcare.service.ticket" data-fos-id="' + r.id + '" style="cursor:pointer"><div class="fos_row_main"><div class="fos_row_title">' + esc(r.name || 'Ticket') + ' · ' + esc(m2o(r.site_name || r.customer_id)) + ' ' + F.badge(r.state) + ' ' + F.badge(r.tat_status) + '</div><div class="fos_row_sub">' + esc(String(r.category || '').replace(/_/g, ' ')) + ' · due ' + esc(PC.fmtDateTime(r.due_on)) + ' · ' + esc(m2o(r.assigned_technician_id, 'Unassigned')) + ' · ' + esc(r.description || '').slice(0, 90) + '</div></div>' + actionButtons('padcare.service.ticket', r, 2) + '</div>';
    });
    html += '</div></div>';
    body.innerHTML = html;

    var newDay = body.querySelector('#fos_new_day');
    if (newDay) newDay.addEventListener('click', function () { PC.openNew('padcare.field.day'); });
    Array.prototype.forEach.call(body.querySelectorAll('[data-fos-new-card]'), function (b) {
      b.addEventListener('click', function (ev) {
        ev.stopPropagation();
        PC.toast('Create the service card, then select stop #' + b.getAttribute('data-fos-new-card') + '.', 'info', 3500);
        PC.openNew('padcare.service.card');
      });
    });
    bindRowActions(body, records, reload);
    async function reload() { await renderMyDay(body); }
    return reload;
  }

  /* ======================================================================
   * Trackers & Audit
   * ====================================================================== */
  async function renderTrackers(body) {
    var res = await Promise.allSettled([
      PC.api.searchRead('padcare.service.ticket', [['state', 'not in', ['closed', 'cancelled']]], ['id', 'name', 'site_name', 'category', 'state', 'due_on', 'tat_status', 'escalation_level', 'escalated_to_id', 'owner_id', 'assigned_technician_id', 'priority', 'pause_reason', 'sla_reminder_sent'], { order: 'due_on asc', limit: 200 }),
      PC.api.searchRead('padcare.service.ticket', [['rating', '>', 0], ['rating', '<=', 3]], ['id', 'name', 'site_name', 'rating', 'rating_comment', 'low_rating_followup_due', 'state', 'resolved_on'], { order: 'id desc', limit: 50 }),
      PC.api.searchRead('padcare.installation', [['state', '=', 'proof_captured']], ['id', 'name', 'site_name', 'technician_id', 'proof_timestamp', 'geo_distance_m', 'geo_flagged', 'proof_sync_state', 'installed_qty'], { order: 'id desc', limit: 60 }),
      PC.callKw('padcare.field.beat', 'coverage_gaps', [], {}),
      PC.api.searchRead('padcare.field.beat', [['deviation_log', '!=', false]], ['id', 'name', 'beat_date', 'zone', 'deviation_log', 'state'], { order: 'id desc', limit: 40 }),
      PC.api.searchRead('padcare.waste.bag', [], ['id', 'tag', 'site_name', 'collection_date', 'weight_kg', 'weighed', 'weighed_at_warehouse', 'estimated', 'reweigh_required', 'overweight', 'secondary_transport', 'mixed_rejected', 'rejected_reason', 'stop_id', 'day_id', 'customer_id', 'sequence', 'notes'], { order: 'id desc', limit: 200 }),
      PC.api.searchRead('padcare.trip.log', [['receipt_flagged', '=', true]], ['id', 'name', 'day_id', 'stop_id', 'mode', 'distance_km', 'fare', 'fuel_cost', 'purpose', 'technician_id'], { order: 'id desc', limit: 50 }),
      PC.api.searchRead('padcare.installation', [['proof_rejected_reason', '!=', false]], ['id', 'name', 'site_name', 'proof_rejected_reason', 'recapture_due_on', 'state', 'technician_id'], { order: 'id desc', limit: 30 }),
    ]);
    function val(i, d) { return res[i].status === 'fulfilled' ? (res[i].value || d) : d; }
    var tkts = val(0, []), low = val(1, []), proofs = val(2, []), gaps = val(3, []), devs = val(4, []), bags = val(5, []), trips = val(6, []), rejects = val(7, []);
    var records = { 'padcare.service.ticket': tkts.concat(low), 'padcare.installation': proofs.concat(rejects), 'padcare.waste.bag': bags, 'padcare.field.beat': devs, 'padcare.trip.log': trips };
    var canSweep = can(['CS', 'SUP', 'OPS', 'ADM', 'ONB', 'FIN', 'CEO']);
    var now = new Date();
    function pct(due, created) {
      if (!due) return '';
      var d = new Date(String(due).replace(' ', 'T'));
      if (isNaN(d.getTime())) return '';
      var consumed = 1 - ((d.getTime() - now.getTime()) / (24 * 3600 * 1000 * 2));
      return Math.round(consumed * 100);
    }
    var html = '';
    // 1. TAT & SLA tracker
    html += '<div class="pc_card fos_card"><h3>TAT &amp; SLA tracker <span class="fos_head_acts">' + (canSweep ? '<button type="button" class="btn btn-sm btn-primary" id="fos_sla_sweep">▶ Run SLA sweep (50/100/150%)</button>' : '') + '<button type="button" class="btn btn-sm btn-secondary" data-fos-link="padcareone.action_service_tickets">Open tickets</button></span></h3>' +
      '<div class="fos_table_wrap"><table class="fos_table"><thead><tr><th>Ticket</th><th>Site</th><th>Category</th><th>Queue / owner</th><th>Due (TAT)</th><th>Status</th><th>Escalation</th><th></th></tr></thead><tbody>';
    if (!tkts.length) html += '<tr><td colspan="8" class="fos_td_empty">No open tickets.</td></tr>';
    tkts.forEach(function (t) {
      var overdue = t.due_on && new Date(String(t.due_on).replace(' ', 'T')).getTime() < now.getTime();
      html += '<tr class="fos_tr" data-fos-open="padcare.service.ticket" data-fos-id="' + t.id + '"><td><b>' + esc(t.name) + '</b></td><td>' + esc(m2o(t.site_name)) + '</td><td>' + esc(String(t.category || '').replace(/_/g, ' ')) + '</td><td>' + esc(m2o(t.owner_id, '—')) + '</td>' +
        '<td>' + esc(PC.fmtDateTime(t.due_on)) + (overdue ? '<div class="fos_small_bad">overdue</div>' : '') + '</td><td>' + F.badge(t.state) + ' ' + F.badge(t.tat_status) + (t.pause_reason ? '<div class="fos_small_muted">paused: ' + esc(t.pause_reason) + '</div>' : '') + '</td>' +
        '<td>L' + esc(t.escalation_level || 0) + (t.escalated_to_id ? ' · ' + esc(m2o(t.escalated_to_id)) : '') + (t.sla_reminder_sent ? '<div class="fos_small_muted">50% reminder sent</div>' : '') + '</td>' +
        '<td class="fos_td_acts">' + actionButtons('padcare.service.ticket', t, 1) + '</td></tr>';
    });
    html += '</tbody></table></div></div>';

    // 2. Proof verification queue
    html += '<div class="pc_card fos_card" style="margin-top:14px"><h3>Installation proof verification queue (PAR-915) <span class="badge ' + (proofs.length ? 'badge-warn' : 'badge-good') + '">' + proofs.length + '</span></h3><div class="fos_table_wrap"><table class="fos_table"><thead><tr><th>Installation</th><th>Site</th><th>Technician</th><th>Proof captured</th><th>Geotag</th><th>Sync</th><th></th></tr></thead><tbody>';
    if (!proofs.length) html += '<tr><td colspan="7" class="fos_td_empty">No proof waiting for verification.</td></tr>';
    proofs.forEach(function (p) {
      html += '<tr class="fos_tr" data-fos-open="padcare.installation" data-fos-id="' + p.id + '"><td><b>' + esc(p.name) + '</b></td><td>' + esc(m2o(p.site_name)) + '</td><td>' + esc(m2o(p.technician_id, '—')) + '</td><td>' + esc(PC.fmtDateTime(p.proof_timestamp)) + '</td><td>' + esc(Number(p.geo_distance_m || 0).toFixed(0)) + ' m ' + (p.geo_flagged ? '<span class="badge badge-bad">Flagged &gt; 250 m</span>' : '<span class="badge badge-good">OK</span>') + '</td><td>' + esc(String(p.proof_sync_state || '').replace(/_/g, ' ')) + '</td><td class="fos_td_acts">' + actionButtons('padcare.installation', p, 2) + '</td></tr>';
    });
    html += '</tbody></table></div>';
    if (rejects.length) {
      html += '<h4 class="fos_sub_h">Rejected proofs awaiting recapture</h4><div class="fos_rows">';
      rejects.forEach(function (p) { html += '<div class="fos_row fos_row_sm" data-fos-open="padcare.installation" data-fos-id="' + p.id + '" style="cursor:pointer"><div class="fos_row_main"><div class="fos_row_title">' + esc(p.name) + ' · ' + esc(m2o(p.site_name)) + ' ' + F.badge(p.state, p.state === 'draft' ? 'Reservation Pending' : null) + '</div><div class="fos_row_sub">' + esc(p.proof_rejected_reason || '') + ' · recapture by ' + esc(PC.fmtDate(p.recapture_due_on)) + ' · ' + esc(m2o(p.technician_id, '')) + '</div></div></div>'; });
      html += '</div>';
    }
    html += '</div>';

    // 3. Coverage & deviations
    html += '<div class="fos_grid2" style="margin-top:14px">' +
      '<div class="pc_card fos_card"><h3>Beat coverage gaps <span class="badge ' + (gaps.length ? 'badge-bad' : 'badge-good') + '">' + gaps.length + '</span></h3>' +
      '<div class="fos_help">Every active site must sit in exactly one beat plan; uncovered sites are not billable (S1).</div>' +
      (gaps.length ? '<div class="fos_rows">' + gaps.map(function (g) { return '<div class="fos_row fos_row_sm" data-fos-open="padcare.customer" data-fos-id="' + g.customer_id + '" style="cursor:pointer"><div class="fos_row_main"><div class="fos_row_title">' + esc(g.site_name) + '</div><div class="fos_row_sub">' + esc(g.customer || '') + '</div></div><span class="badge badge-bad">Coverage gap</span></div>'; }).join('') + '</div>'
        : '<div class="fos_empty">✓ All active sites are covered by at least one beat plan.</div>') + '</div>' +
      '<div class="pc_card fos_card"><h3>Post-lock beat deviations <span class="badge badge-neutral">' + devs.length + '</span></h3>' +
      (devs.length ? '<div class="fos_rows">' + devs.map(function (b) { return '<div class="fos_row fos_row_sm" data-fos-open="padcare.field.beat" data-fos-id="' + b.id + '" style="cursor:pointer"><div class="fos_row_main"><div class="fos_row_title">' + esc(b.name) + ' · ' + esc(b.zone || '') + ' ' + F.badge(b.state) + '</div><div class="fos_row_sub">' + esc(b.deviation_log || '').slice(0, 220) + '</div></div></div>'; }).join('') + '</div>'
        : '<div class="fos_empty">No post-lock deviations logged. Locked beats (PAR-916) log every change here.</div>') + '</div></div>';

    // 4. Waste & fleet
    var siteTotals = {};
    bags.forEach(function (b) {
      if (b.mixed_rejected) return;
      var key = b.site_name || 'Unknown site';
      siteTotals[key] = (siteTotals[key] || 0) + Number(b.weight_kg || 0);
    });
    html += '<div class="pc_card fos_card" style="margin-top:14px"><h3>Waste reconciliation (PAR-904 / PAR-041) <span class="badge badge-info">' + bags.length + ' bags</span></h3>' +
      '<div class="fos_site_totals">' + (Object.keys(siteTotals).length ? Object.keys(siteTotals).map(function (k) { return '<div class="fos_site_total"><b>' + esc(siteTotals[k].toFixed(1)) + ' kg</b><span>' + esc(k) + '</span></div>'; }).join('') : '<div class="fos_empty">No weighed bags yet.</div>') + '</div>' +
      '<div class="fos_table_wrap"><table class="fos_table"><thead><tr><th>Bag tag</th><th>Site</th><th>Date</th><th>Seq</th><th>Weight</th><th>Flags</th><th></th></tr></thead><tbody>';
    if (!bags.length) html += '<tr><td colspan="7" class="fos_td_empty">No waste bags recorded.</td></tr>';
    bags.forEach(function (b) {
      var flags = '';
      if (b.weighed_at_warehouse) flags += ' <span class="badge badge-good">Weighed</span>'; else flags += ' <span class="badge badge-warn">Pending weigh</span>';
      if (b.estimated) flags += ' <span class="badge badge-info">Estimated</span>';
      if (b.overweight) flags += ' <span class="badge badge-bad">Overweight &gt; 20 kg · secondary transport</span>';
      if (b.mixed_rejected) flags += ' <span class="badge badge-bad">Mixed · rejected</span>';
      html += '<tr class="fos_tr" data-fos-open="padcare.waste.bag" data-fos-id="' + b.id + '"><td><b>' + esc(b.tag || ('Bag #' + b.id)) + '</b></td><td>' + esc(b.site_name || '') + '</td><td>' + esc(PC.fmtDate(b.collection_date)) + '</td><td>' + esc(b.sequence || '') + '</td><td>' + esc(Number(b.weight_kg || 0).toFixed(1)) + ' kg</td><td>' + flags + '</td><td class="fos_td_acts">' + actionButtons('padcare.waste.bag', b, 2) + '</td></tr>';
    });
    html += '</tbody></table></div></div>';

    html += '<div class="fos_grid2" style="margin-top:14px"><div class="pc_card fos_card"><h3>Low-rating follow-ups (PAR-045) <span class="badge ' + (low.length ? 'badge-warn' : 'badge-good') + '">' + low.length + '</span></h3>';
    if (!low.length) html += '<div class="fos_empty">No low ratings (≤ 3) requiring a 24h CS follow-up.</div>';
    else {
      html += '<div class="fos_rows">';
      low.forEach(function (t) { html += '<div class="fos_row fos_row_sm" data-fos-open="padcare.service.ticket" data-fos-id="' + t.id + '" style="cursor:pointer"><div class="fos_row_main"><div class="fos_row_title">' + esc(t.name) + ' · ' + esc(m2o(t.site_name)) + ' <span class="badge badge-bad">' + esc(t.rating) + '/5</span></div><div class="fos_row_sub">' + esc(t.rating_comment || '') + ' · follow-up due ' + esc(PC.fmtDateTime(t.low_rating_followup_due)) + ' · ' + esc(F.label(t.state)) + '</div></div></div>'; });
      html += '</div>';
    }
    html += '</div><div class="pc_card fos_card"><h3>Trip receipt flags (PAR-912) <span class="badge ' + (trips.length ? 'badge-warn' : 'badge-good') + '">' + trips.length + '</span></h3>';
    if (!trips.length) html += '<div class="fos_empty">No trips flagged for a missing receipt.</div>';
    else {
      html += '<div class="fos_rows">';
      trips.forEach(function (t) { html += '<div class="fos_row fos_row_sm" data-fos-open="padcare.trip.log" data-fos-id="' + t.id + '" style="cursor:pointer"><div class="fos_row_main"><div class="fos_row_title">' + esc(t.name) + ' · ' + esc(String(t.mode || '').replace(/_/g, ' ')) + ' · ' + esc(Number(t.distance_km || 0)) + ' km</div><div class="fos_row_sub">' + esc(m2o(t.technician_id, '')) + ' · ' + esc(t.purpose || '') + ' · fuel ₹' + esc(Number(t.fuel_cost || 0)) + ' / fare ₹' + esc(Number(t.fare || 0)) + '</div></div><span class="badge badge-warn">Receipt missing</span></div>'; });
      html += '</div>';
    }
    html += '</div></div>';
    body.innerHTML = html;

    var sweep = body.querySelector('#fos_sla_sweep');
    if (sweep) sweep.addEventListener('click', async function () {
      sweep.disabled = true;
      try {
        var out = await PC.callKw('padcare.service.ticket', 'check_all_sla', [], {});
        PC.toast('SLA sweep finished for ' + ((out && out.length) || 0) + ' open ticket(s).', 'good');
        await reload();
      } catch (e) { sweep.disabled = false; PC.showError(e, 'SLA sweep'); }
    });
    Array.prototype.forEach.call(body.querySelectorAll('[data-fos-link]'), function (b) {
      b.addEventListener('click', function (ev) { ev.stopPropagation(); PC.openAction(b.getAttribute('data-fos-link')); });
    });
    bindRowActions(body, records, reload);
    async function reload() { await renderTrackers(body); }
    return reload;
  }
})(window.PC);
