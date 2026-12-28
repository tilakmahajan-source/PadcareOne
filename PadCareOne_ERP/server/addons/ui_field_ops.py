"""Odoo-style view arches and window actions for FieldOS (WF-03 / WF-07 / WF-09)."""

VIEWS = {}
ACTIONS = {}

VIEWS["padcare.field.technician"] = {
    "list": """<list string="Technicians" search_field="code,name,phone,city" default_order="id desc">
  <field name="code" widget="badge"/>
  <field name="name"/>
  <field name="user_id"/>
  <field name="phone"/>
  <field name="city"/>
  <field name="ppe_issued" widget="boolean"/>
  <field name="active" widget="boolean"/>
</list>""",
    "form": """<form string="Technician" create_label="New Technician">
  <sheet>
    <div class="oe_title"><h1><field name="name" placeholder="Technician name"/></h1><field name="code" readonly="1" class="oe_code"/></div>
    <group>
      <group string="Profile">
        <field name="user_id"/>
        <field name="phone"/>
        <field name="city"/>
        <field name="active"/>
      </group>
      <group string="Field Readiness">
        <field name="ppe_issued"/>
        <field name="skills" placeholder="Skills / certifications"/>
        <field name="notes"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.field.vehicle"] = {
    "list": """<list string="Vehicles" search_field="code,name,registration_no" default_order="id desc">
  <field name="code" widget="badge"/>
  <field name="name"/>
  <field name="vehicle_type"/>
  <field name="registration_no"/>
  <field name="capacity_kg"/>
  <field name="active" widget="boolean"/>
</list>""",
    "form": """<form string="Vehicle" create_label="New Vehicle">
  <sheet>
    <div class="oe_title"><h1><field name="name" placeholder="Vehicle name"/></h1><field name="code" readonly="1" class="oe_code"/></div>
    <group>
      <group string="Vehicle"><field name="vehicle_type"/><field name="registration_no"/><field name="capacity_kg"/><field name="active"/></group>
      <group string="Notes"><field name="notes"/></group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.field.beat"] = {
    "list": """<list string="Beat Plans" search_field="name,zone" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="beat_date"/>
  <field name="zone"/>
  <field name="technician_id"/>
  <field name="vehicle_id"/>
  <field name="route_mode"/>
  <field name="state" widget="badge"/>
</list>""",
    "form": """<form string="Beat Plan" create_label="New Beat Plan">
  <header>
    <button name="action_publish" type="object" string="Publish Beat" class="btn-primary" groups="padcareone.group_ops,padcareone.group_supervisor" invisible="state != 'draft'"/>
    <button name="action_lock" type="object" string="Lock Beat" class="btn-primary" groups="padcareone.group_ops" invisible="state != 'published'"/>
    <field name="state" widget="statusbar" statusbar_visible="draft,published,locked"/>
  </header>
  <sheet>
    <div class="oe_title"><h1><field name="name" readonly="1"/></h1></div>
    <div class="oe_button_box">
      <pc-stat model="padcare.field.beat.line" field="beat_id" string="Stops" icon="pin"/>
      <pc-stat model="padcare.field.day" field="beat_id" string="Field Days" icon="cal"/>
    </div>
    <pc-note type="info">Beat lock cut-off is the previous day (PAR-916). Post-lock changes are logged as deviations and reported in the coverage gap report.</pc-note>
    <group>
      <group string="Beat">
        <field name="beat_date" readonly="state != 'draft'"/>
        <field name="zone" readonly="state != 'draft'"/>
        <field name="technician_id" readonly="state != 'draft'"/>
        <field name="vehicle_id" readonly="state != 'draft'"/>
      </group>
      <group string="Sequencing">
        <field name="route_mode" readonly="state != 'draft'"/>
        <field name="route_reason" readonly="state != 'draft'" placeholder="Required for manual sequence / maps failure"/>
        <field name="published_on" readonly="1"/>
        <field name="locked_on" readonly="1"/>
      </group>
    </group>
    <group>
      <group string="Post-lock Deviations"><field name="deviation_log" readonly="1"/></group>
      <group string="Notes"><field name="notes" readonly="state != 'draft'"/></group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.field.beat.line"] = {
    "list": """<list string="Beat Stops" search_field="site_name,site_address,eta" default_order="beat_id,sequence">
  <field name="beat_id"/>
  <field name="sequence"/>
  <field name="site_name"/>
  <field name="customer_id"/>
  <field name="eta"/>
  <field name="stop_minutes"/>
  <field name="extra_locations"/>
  <field name="frequency"/>
  <field name="ticket_id"/>
</list>""",
    "form": """<form string="Beat Stop" create_label="New Beat Stop">
  <sheet>
    <div class="oe_title"><h1><field name="site_name" placeholder="Site name"/></h1></div>
    <group>
      <group string="Stop">
        <field name="beat_id"/>
        <field name="customer_id"/>
        <field name="site_address"/>
        <field name="sequence"/>
        <field name="eta"/>
        <field name="frequency"/>
      </group>
      <group string="Effort &amp; Tasks">
        <field name="extra_locations"/>
        <field name="stop_minutes"/>
        <field name="ticket_id"/>
        <field name="notes"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.installation"] = {
    "list": """<list string="Installations" search_field="name,site_name,challan_no,reservation_ref" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="customer_id"/>
  <field name="site_name"/>
  <field name="install_date"/>
  <field name="technician_id"/>
  <field name="challan_no"/>
  <field name="state" widget="badge"/>
</list>""",
    "form": """<form string="Installation" create_label="New Installation">
  <header>
    <button name="action_start_installation" type="object" string="Start Installation" class="btn-primary" groups="padcareone.group_technician,padcareone.group_supervisor" invisible="state != 'technician_assigned'"/>
    <button name="action_complete" type="object" string="Complete" class="btn-primary" groups="padcareone.group_ops" invisible="state != 'verified'"/>
    <field name="state" widget="statusbar" statusbar_visible="draft,scheduled,gate_pass_pending,route_planned,technician_assigned,installation_in_progress,proof_captured,verified,completed"/>
  </header>
  <sheet>
    <div class="oe_title"><h1><field name="name" readonly="1"/></h1></div>
    <div class="oe_button_box">
      <pc-stat model="padcare.sale.order" field="id" string="Sales Order" icon="doc"/>
      <pc-stat model="padcare.customer" field="id" string="Customer" icon="org"/>
    </div>
    <pc-note type="warn">Workflow gates: active reservation -> issued challan -> mandatory survey -> schedule within reservation validity -> gate pass (flagged sites) -> route planned -> technician &amp; load acknowledgement -> installation &amp; proof -> OPS verification -> completion.</pc-note>
    <group>
      <group string="Site &amp; Requirement">
        <field name="sale_order_id" readonly="state != 'draft'"/>
        <field name="customer_id" readonly="1"/>
        <field name="site_name" readonly="state != 'draft'"/>
        <field name="site_address" readonly="state != 'draft'"/>
        <field name="city" readonly="state != 'draft'"/>
        <field name="contact_person" readonly="state != 'draft'"/>
        <field name="contact_phone" readonly="state != 'draft'"/>
        <field name="required_date" readonly="state != 'draft'"/>
        <field name="required_qty" readonly="state != 'draft'"/>
        <field name="vm_required" readonly="state != 'draft'"/>
      </group>
      <group string="S1 Stock Reservation">
        <field name="reservation_ref" readonly="1"/>
        <field name="reservation_active" readonly="1"/>
        <field name="reserved_qty" readonly="1"/>
        <field name="reserved_serials" readonly="1"/>
        <field name="reservation_valid_till" readonly="1"/>
        <field name="shortage_flag" readonly="1"/>
        <field name="shortage_reason" readonly="1"/>
      </group>
    </group>
    <group>
      <group string="S2 Dispatch &amp; Challan">
        <field name="challan_no" readonly="1"/>
        <field name="challan_date" readonly="1"/>
        <field name="challan_qty" readonly="1"/>
        <field name="challan_serials" readonly="1"/>
        <field name="invoice_required" readonly="1"/>
        <field name="invoice_copy_attached" readonly="1"/>
        <field name="invoice_exception_approved" readonly="1"/>
      </group>
      <group string="S3 Pre-install Survey &amp; Schedule">
        <field name="survey_done" readonly="1"/>
        <field name="survey_date" readonly="1"/>
        <field name="survey_attempts" readonly="1"/>
        <field name="survey_mounting_space" readonly="1"/>
        <field name="survey_power" readonly="1"/>
        <field name="survey_network" readonly="1"/>
        <field name="extra_locations" readonly="1"/>
        <field name="install_date" readonly="1"/>
        <field name="install_time_slot" readonly="1"/>
      </group>
    </group>
    <group>
      <group string="S4 Gate Pass &amp; S5 Route">
        <field name="gate_pass_required" readonly="1"/>
        <field name="gate_pass_status" readonly="1"/>
        <field name="gate_pass_no" readonly="1"/>
        <field name="gate_pass_issuer" readonly="1"/>
        <field name="gate_pass_valid_from" readonly="1"/>
        <field name="gate_pass_valid_to" readonly="1"/>
        <field name="route_date" readonly="1"/>
        <field name="route_sequence" readonly="1"/>
        <field name="route_eta" readonly="1"/>
        <field name="stop_minutes" readonly="1"/>
        <field name="beat_id" readonly="1"/>
      </group>
      <group string="S6 Technician &amp; Load Handover">
        <field name="technician_id" readonly="1"/>
        <field name="vehicle_id" readonly="1"/>
        <field name="ppe_checked" readonly="1"/>
        <field name="load_ack" readonly="1"/>
        <field name="load_ack_challan_no" readonly="1"/>
      </group>
    </group>
    <group>
      <group string="S7-S8 Execution &amp; Proof">
        <field name="agreed_position" readonly="1"/>
        <field name="actual_position" readonly="1"/>
        <field name="installed_serials" readonly="1"/>
        <field name="installed_qty" readonly="1"/>
        <field name="client_signature" readonly="1"/>
        <field name="position_deviation_note" readonly="1"/>
        <field name="proof_photo_site" readonly="1"/>
        <field name="proof_photo_asset" readonly="1"/>
        <field name="proof_geotag" readonly="1"/>
        <field name="geo_distance_m" readonly="1"/>
        <field name="geo_flagged" readonly="1"/>
        <field name="proof_timestamp" readonly="1"/>
        <field name="proof_receipt" readonly="1"/>
        <field name="proof_sync_state" readonly="1"/>
      </group>
      <group string="S9 Verification &amp; Exceptions">
        <field name="verified_by_id" readonly="1"/>
        <field name="verified_on" readonly="1"/>
        <field name="proof_rejected_reason" readonly="1"/>
        <field name="recapture_due_on" readonly="1"/>
        <field name="completed_on" readonly="1"/>
        <field name="defer_reason_code" readonly="1"/>
        <field name="defer_notes" readonly="1"/>
        <field name="defer_new_date" readonly="1"/>
        <field name="kam_notified" readonly="1"/>
        <field name="remarks" readonly="state == 'completed' || state == 'cancelled'"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

ACTIONS.update({
    "padcareone.action_field_technicians": ("Field Technicians", "padcare.field.technician", []),
    "padcareone.action_field_vehicles": ("Field Vehicles", "padcare.field.vehicle", []),
    "padcareone.action_field_beats": ("Beat Plans", "padcare.field.beat", []),
    "padcareone.action_field_beat_lines": ("Beat Stops", "padcare.field.beat.line", []),
    "padcareone.action_installations": ("Installations", "padcare.installation", []),
    "padcareone.action_service_tickets": ("Service Tickets", "padcare.service.ticket", []),
    "padcareone.action_field_days": ("Field Days", "padcare.field.day", []),
    "padcareone.action_field_stops": ("Field Stops", "padcare.field.stop", []),
    "padcareone.action_service_cards": ("Service Cards", "padcare.service.card", []),
    "padcareone.action_waste_bags": ("Waste Bags", "padcare.waste.bag", []),
    "padcareone.action_trip_logs": ("Trip Logs", "padcare.trip.log", []),
})

VIEWS["padcare.service.ticket"] = {
    "list": """<list string="Service Tickets" search_field="name,site_name,description,asset_ref" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="customer_id"/>
  <field name="site_name"/>
  <field name="category"/>
  <field name="queue"/>
  <field name="owner_id"/>
  <field name="assigned_technician_id"/>
  <field name="due_on"/>
  <field name="tat_status" widget="badge"/>
  <field name="state" widget="badge"/>
</list>""",
    "form": """<form string="Service Ticket" create_label="New Service Ticket">
  <header>
    <button name="action_start" type="object" string="Start Work" class="btn-primary" groups="padcareone.group_technician,padcareone.group_supervisor" invisible="state != 'assigned' &amp;&amp; state != 'reopened'"/>
    <field name="state" widget="statusbar" statusbar_visible="open,assigned,in_progress,pending_customer,resolved,closed"/>
  </header>
  <sheet>
    <div class="oe_title"><h1><field name="name" readonly="1"/></h1></div>
    <pc-note type="warn">TAT: refill 24h (PAR-001); all other categories 48h (PAR-002). SLA flags are system-set at 50% / 100% / 150%. Pause only on Pending Customer with a reason.</pc-note>
    <group>
      <group string="Intake">
        <field name="customer_id" readonly="state != 'open'"/>
        <field name="site_name" readonly="state != 'open'"/>
        <field name="site_address" readonly="state != 'open'"/>
        <field name="channel" readonly="state != 'open'"/>
        <field name="category" readonly="state != 'open'"/>
        <field name="description" readonly="state != 'open'"/>
        <field name="requester_name" readonly="state != 'open'"/>
        <field name="requester_phone" readonly="state != 'open'"/>
        <field name="requester_verified" readonly="1"/>
      </group>
      <group string="Linkage">
        <field name="sale_order_id" readonly="state != 'open'"/>
        <field name="asset_ref" readonly="state != 'open'"/>
        <field name="invoice_ref" readonly="state != 'open'"/>
        <field name="service_visit_ref" readonly="state != 'open'"/>
        <field name="unlinked_flag" readonly="1"/>
        <field name="unlinked_accepted" readonly="1"/>
        <field name="unlinked_accepted_by_id" readonly="1"/>
      </group>
    </group>
    <group>
      <group string="Routing &amp; TAT">
        <field name="queue" readonly="1"/>
        <field name="owner_id" readonly="1"/>
        <field name="priority" readonly="state == 'closed' || state == 'cancelled'"/>
        <field name="created_on" readonly="1"/>
        <field name="due_on" readonly="1"/>
        <field name="first_response_on" readonly="1"/>
        <field name="tat_status" readonly="1"/>
        <field name="sla_reminder_sent" readonly="1"/>
        <field name="escalation_level" readonly="1"/>
        <field name="escalated_to_id" readonly="1"/>
        <field name="escalated_at" readonly="1"/>
        <field name="pause_reason" readonly="1"/>
        <field name="paused_minutes" readonly="1"/>
      </group>
      <group string="Resolution">
        <field name="assignment_mode" readonly="1"/>
        <field name="adhoc_approved" readonly="1"/>
        <field name="assigned_technician_id" readonly="1"/>
        <field name="assignment_note" readonly="1"/>
        <field name="root_cause_code" readonly="1"/>
        <field name="resolution_summary" readonly="1"/>
        <field name="proof_photo" readonly="1"/>
        <field name="service_card_ref" readonly="1"/>
        <field name="replacement_serial" readonly="1"/>
        <field name="readings" readonly="1"/>
      </group>
    </group>
    <group>
      <group string="Confirmation &amp; Rating">
        <field name="resolved_on" readonly="1"/>
        <field name="confirmed_by_customer" readonly="1"/>
        <field name="rating" readonly="1"/>
        <field name="rating_comment" readonly="1"/>
        <field name="low_rating_followup_due" readonly="1"/>
        <field name="auto_close_due" readonly="1"/>
        <field name="auto_closed" readonly="1"/>
        <field name="reopened_count" readonly="1"/>
        <field name="closed_on" readonly="1"/>
      </group>
      <group string="Intake Note"><field name="ps_note" readonly="state != 'open'"/></group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.field.day"] = {
    "list": """<list string="Field Days" search_field="name,challan_no" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="day_date"/>
  <field name="technician_id"/>
  <field name="vehicle_id"/>
  <field name="state" widget="badge"/>
  <field name="planned_stops"/>
  <field name="completed_stops"/>
  <field name="missed_stops"/>
  <field name="billable_stops"/>
</list>""",
    "form": """<form string="Field Day" create_label="New Field Day">
  <header>
    <button name="action_publish_route" type="object" string="Publish Route" class="btn-primary" groups="padcareone.group_ops,padcareone.group_supervisor" invisible="state != 'planning'"/>
    <button name="action_depart" type="object" string="Depart" class="btn-primary" groups="padcareone.group_technician,padcareone.group_supervisor" invisible="state != 'loaded'"/>
    <button name="action_start_closing" type="object" string="Start Closing" class="btn-primary" groups="padcareone.group_technician,padcareone.group_supervisor,padcareone.group_ops" invisible="state != 'in_field'"/>
    <field name="state" widget="statusbar" statusbar_visible="planning,route_published,loaded,in_field,closing,closed,closed_with_exceptions"/>
  </header>
  <sheet>
    <div class="oe_title"><h1><field name="name" readonly="1"/></h1></div>
    <div class="oe_button_box">
      <pc-stat model="padcare.field.stop" field="day_id" string="Stops" icon="pin"/>
      <pc-stat model="padcare.service.card" field="day_id" string="Service Cards" icon="card"/>
      <pc-stat model="padcare.waste.bag" field="day_id" string="Waste Bags" icon="bag"/>
    </div>
    <pc-note type="info">S3 load = planned requirement + buffer; load acknowledgement is mandatory before departure. S6 visit cannot close without a complete service card. S7 waste is weighed at Pashan warehouse. S8 every planned stop must be a service card or an explicit missed record with reason + reschedule date.</pc-note>
    <group>
      <group string="Day &amp; Route">
        <field name="day_date" readonly="state != 'planning'"/>
        <field name="beat_id" readonly="state != 'planning'"/>
        <field name="technician_id" readonly="state != 'planning'"/>
        <field name="vehicle_id" readonly="state != 'planning'"/>
        <field name="route_published_on" readonly="1"/>
        <field name="planned_stops" readonly="1"/>
        <field name="completed_stops" readonly="1"/>
        <field name="missed_stops" readonly="1"/>
        <field name="billable_stops" readonly="1"/>
      </group>
      <group string="Daily Load Handover">
        <field name="challan_no" readonly="1"/>
        <field name="invoice_required" readonly="state != 'planning'"/>
        <field name="invoice_copy_attached" readonly="1"/>
        <field name="ppe_issued" readonly="1"/>
        <field name="accessories_checked" readonly="1"/>
        <field name="load_ack" readonly="1"/>
        <field name="load_ack_by_id" readonly="1"/>
        <field name="loaded_liner_qty" readonly="1"/>
        <field name="loaded_pad_qty" readonly="1"/>
        <field name="loaded_accessory_qty" readonly="1"/>
        <field name="loaded_buffer_qty" readonly="1"/>
      </group>
    </group>
    <group>
      <group string="End-of-Day Reconciliation">
        <field name="consumed_qty" readonly="1"/>
        <field name="returned_qty" readonly="1"/>
        <field name="loaded_on" readonly="1"/>
        <field name="departed_on" readonly="1"/>
        <field name="closed_on" readonly="1"/>
        <field name="exceptions_summary" readonly="1"/>
        <field name="close_notes" readonly="1"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.field.stop"] = {
    "list": """<list string="Field Stops" search_field="name,site_name,site_address" default_order="day_id,sequence">
  <field name="name" widget="badge"/>
  <field name="day_id"/>
  <field name="sequence"/>
  <field name="site_name"/>
  <field name="eta"/>
  <field name="service_mode"/>
  <field name="status" widget="badge"/>
  <field name="billable" widget="boolean"/>
</list>""",
    "form": """<form string="Field Stop" create_label="New Field Stop">
  <header>
    <button name="action_start" type="object" string="Start Stop" class="btn-primary" groups="padcareone.group_technician,padcareone.group_supervisor" invisible="status != 'planned'"/>
    <field name="status" widget="statusbar" statusbar_visible="planned,in_progress,completed,missed"/>
  </header>
  <sheet>
    <div class="oe_title"><h1><field name="site_name" readonly="status != 'planned'"/></h1><field name="name" readonly="1" class="oe_code"/></div>
    <group>
      <group string="Visit">
        <field name="day_id" readonly="status != 'planned'"/>
        <field name="beat_line_id" readonly="status != 'planned'"/>
        <field name="customer_id" readonly="status != 'planned'"/>
        <field name="site_address" readonly="status != 'planned'"/>
        <field name="sequence" readonly="status != 'planned'"/>
        <field name="eta" readonly="status != 'planned'"/>
        <field name="planned_duration_min" readonly="status != 'planned'"/>
        <field name="ticket_id" readonly="status != 'planned'"/>
      </group>
      <group string="Outcome">
        <field name="service_mode" readonly="1"/>
        <field name="consumables_used" readonly="1"/>
        <field name="asset_condition" readonly="1"/>
        <field name="service_card_id" readonly="1"/>
        <field name="arrival_at" readonly="1"/>
        <field name="departure_at" readonly="1"/>
        <field name="billable" readonly="1"/>
        <field name="missed_reason_code" readonly="1"/>
        <field name="missed_notes" readonly="1"/>
        <field name="reschedule_date" readonly="1"/>
        <field name="offline_sync" readonly="status == 'completed' || status == 'missed'"/>
        <field name="notes" readonly="status == 'completed'"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.service.card"] = {
    "list": """<list string="Service Cards" search_field="name,site_name,client_signature,spoc_name" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="visit_date"/>
  <field name="site_name"/>
  <field name="technician_id"/>
  <field name="service_mode"/>
  <field name="asset_condition"/>
  <field name="complete" widget="boolean"/>
</list>""",
    "form": """<form string="Service Card" create_label="New Service Card">
  <header>
    <button name="action_validate" type="object" string="Complete Service Card" class="btn-primary" groups="padcareone.group_technician,padcareone.group_supervisor,padcareone.group_ops" invisible="complete"/>
  </header>
  <sheet>
    <div class="oe_title"><h1><field name="name" readonly="1"/></h1></div>
    <pc-note type="info">One digital service card per visit (PAR-911). A visit cannot close without a complete card: proof photo and client signature or named SPOC are mandatory. Device failure is captured by a Supervisor with a note.</pc-note>
    <group>
      <group string="Visit">
        <field name="stop_id" readonly="complete || id"/>
        <field name="day_id" readonly="1"/>
        <field name="customer_id" readonly="complete"/>
        <field name="site_name" readonly="complete"/>
        <field name="site_address" readonly="complete"/>
        <field name="visit_date" readonly="complete"/>
        <field name="technician_id" readonly="complete"/>
      </group>
      <group string="Service Details">
        <field name="service_mode" readonly="complete"/>
        <field name="consumables_used" readonly="complete"/>
        <field name="refill_done" readonly="complete"/>
        <field name="accessory_replaced" readonly="complete"/>
        <field name="accessory_notes" readonly="complete"/>
        <field name="asset_inspected" readonly="complete"/>
        <field name="asset_condition" readonly="complete"/>
        <field name="damage_ticket_id" readonly="complete"/>
        <field name="readings" readonly="complete"/>
      </group>
    </group>
    <group>
      <group string="Proof &amp; Sign-off">
        <field name="proof_photo" readonly="complete"/>
        <field name="client_signature" readonly="complete"/>
        <field name="spoc_name" readonly="complete"/>
        <field name="offline_sync" readonly="complete"/>
        <field name="device_failure" readonly="complete"/>
        <field name="captured_by_sup" readonly="1"/>
        <field name="completed_on" readonly="1"/>
        <field name="complete" readonly="1"/>
      </group>
      <group string="Remarks"><field name="remarks" readonly="complete"/></group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.waste.bag"] = {
    "list": """<list string="Waste Bags" search_field="tag,site_name" default_order="id desc">
  <field name="tag" widget="badge"/>
  <field name="site_name"/>
  <field name="collection_date"/>
  <field name="sequence"/>
  <field name="weight_kg"/>
  <field name="weighed" widget="boolean"/>
  <field name="estimated" widget="boolean"/>
  <field name="overweight" widget="boolean"/>
  <field name="mixed_rejected" widget="boolean"/>
</list>""",
    "form": """<form string="Waste Bag" create_label="New Waste Bag">
  <sheet>
    <div class="oe_title"><h1><field name="tag" placeholder="Auto-generated bag tag"/></h1></div>
    <pc-note type="info">Tag format PAR-904: site / date / sequence / weight. Weigh each bag at Pashan warehouse; site total = sum of bags. Overweight bags (&gt; PAR-041) need secondary transport; estimated weights are re-weighed at intake.</pc-note>
    <group>
      <group string="Collection">
        <field name="day_id" readonly="weighed_at_warehouse"/>
        <field name="stop_id" readonly="weighed_at_warehouse"/>
        <field name="customer_id" readonly="weighed_at_warehouse"/>
        <field name="site_name" readonly="weighed_at_warehouse"/>
        <field name="collection_date" readonly="weighed_at_warehouse"/>
        <field name="sequence" readonly="weighed_at_warehouse"/>
        <field name="estimated" readonly="weighed_at_warehouse"/>
      </group>
      <group string="Weighing">
        <field name="weight_kg" readonly="weighed_at_warehouse"/>
        <field name="weighed" readonly="1"/>
        <field name="weighed_at_warehouse" readonly="1"/>
        <field name="weighed_on" readonly="1"/>
        <field name="reweigh_required" readonly="1"/>
        <field name="overweight" readonly="1"/>
        <field name="secondary_transport" readonly="1"/>
        <field name="mixed_rejected" readonly="1"/>
        <field name="rejected_reason" readonly="1"/>
        <field name="notes" readonly="weighed_at_warehouse"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.trip.log"] = {
    "list": """<list string="Trip Logs" search_field="name,purpose,mode" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="day_id"/>
  <field name="stop_id"/>
  <field name="mode"/>
  <field name="start_at"/>
  <field name="end_at"/>
  <field name="distance_km"/>
  <field name="fare"/>
  <field name="fuel_cost"/>
  <field name="receipt_flagged" widget="boolean"/>
</list>""",
    "form": """<form string="Trip Log" create_label="New Trip Log">
  <sheet>
    <div class="oe_title"><h1><field name="name" readonly="1"/></h1></div>
    <pc-note type="info">PAR-912 mandatory fields: route stop, mode, start/end, distance, fare or fuel, purpose. No trip without a route stop. Missing receipts are flagged. Breakdown requires alternate mode and re-sequencing.</pc-note>
    <group>
      <group string="Trip">
        <field name="day_id"/>
        <field name="stop_id"/>
        <field name="technician_id" readonly="1"/>
        <field name="mode"/>
        <field name="start_at"/>
        <field name="end_at"/>
        <field name="distance_km"/>
        <field name="purpose"/>
      </group>
      <group string="Costs &amp; Exceptions">
        <field name="fare"/>
        <field name="fuel_cost"/>
        <field name="gate_pass_used"/>
        <field name="maintenance_event"/>
        <field name="maintenance_cost"/>
        <field name="petty_cash"/>
        <field name="receipt_attached"/>
        <field name="receipt_flagged" readonly="1"/>
        <field name="breakdown"/>
        <field name="alternate_mode"/>
        <field name="resequenced"/>
        <field name="notes"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

