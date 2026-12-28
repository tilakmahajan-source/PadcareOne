"""Odoo-style view arches for Renewal Orders, Void Orders and Short Close."""

VIEWS = {}

VIEWS["padcare.renewal.order"] = {
    "list": """<list string="Renewal Orders" search_field="name,po_number" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="base_order_id"/>
  <field name="customer_id"/>
  <field name="new_start_date"/>
  <field name="new_end_date"/>
  <field name="renewal_months"/>
  <field name="renewal_value" widget="monetary"/>
  <field name="state" widget="badge"/>
</list>""",
    "form": """<form string="Renewal Order" create_label="New Renewal Order">
  <header>
    <button name="action_send_quote" type="object" string="Send Quote" class="btn-primary" groups="padcareone.group_onboarding" invisible="state != 'draft'"/>
    <button name="action_confirm_renewal" type="object" string="Confirm Renewal" class="btn-primary" groups="padcareone.group_onboarding" invisible="state != 'quoted'"/>
    <button name="action_cancel" type="object" string="Cancel" groups="padcareone.group_onboarding" invisible="state != 'draft' and state != 'quoted'"/>
    <field name="state" widget="statusbar" statusbar_visible="draft,quoted,renewed"/>
  </header>
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Auto-generated reference"/></h1>
    </div>
    <div class="oe_button_box">
      <pc-stat model="padcare.sale.order" field="id" string="Base Sales Order" icon="🛒"/>
      <pc-stat model="padcare.customer" field="id" string="Customer" icon="🏢"/>
    </div>
    <div invisible="state != 'draft'"><pc-note type="info">Send the renewal quote first, then Confirm Renewal to create the extended Sales Order for the new contract term.</pc-note></div>
    <div invisible="state != 'quoted'"><pc-note type="info">Quote sent. Review the renewal term with the customer, then Confirm Renewal to create the new Sales Order for the extended term.</pc-note></div>
    <div invisible="state != 'renewed'"><pc-note type="success">Renewal confirmed — the new Sales Order is shown in the Renewed Sales Order field.</pc-note></div>
    <div invisible="state != 'cancelled'"><pc-note type="warn">This renewal order was cancelled before confirmation.</pc-note></div>
    <group>
      <group string="Base Order">
        <field name="base_order_id" readonly="1"/>
        <field name="customer_id" readonly="1"/>
        <field name="quote_sent_on" readonly="1"/>
        <field name="renewed_order_id" readonly="1" invisible="not renewed_order_id"/>
      </group>
      <group string="Renewal Term">
        <field name="renewal_months" readonly="state != 'draft'"/>
        <field name="new_start_date" readonly="state != 'draft'"/>
        <field name="new_end_date" readonly="1"/>
        <field name="renewal_value" widget="monetary" readonly="state != 'draft'"/>
        <field name="payment_terms" readonly="state != 'draft'"/>
      </group>
    </group>
    <group>
      <group string="Customer PO (optional)">
        <field name="po_received" readonly="state != 'draft'"/>
        <field name="po_number" readonly="state != 'draft'" invisible="not po_received"/>
        <field name="po_date" readonly="state != 'draft'" invisible="not po_received"/>
        <field name="po_amount" widget="monetary" readonly="state != 'draft'" invisible="not po_received"/>
      </group>
      <group string="Notes">
        <field name="notes" readonly="state != 'draft'" placeholder="Renewal scope notes for the extended term"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.void.order"] = {
    "list": """<list string="Void Orders" search_field="name,remarks" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="sale_order_id"/>
  <field name="customer_id"/>
  <field name="reason" widget="badge"/>
  <field name="void_date"/>
  <field name="state" widget="badge"/>
</list>""",
    "form": """<form string="Void Order" create_label="New Void Order">
  <header>
    <button name="action_confirm_void" type="object" string="Confirm Void" class="btn-primary" groups="padcareone.group_onboarding" invisible="state != 'draft'"/>
    <button name="action_cancel" type="object" string="Cancel" groups="padcareone.group_onboarding" invisible="state != 'draft'"/>
    <field name="state" widget="statusbar" statusbar_visible="draft,voided"/>
  </header>
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Auto-generated reference"/></h1>
    </div>
    <div class="oe_button_box">
      <pc-stat model="padcare.sale.order" field="id" string="Sales Order" icon="🛒"/>
      <pc-stat model="padcare.customer" field="id" string="Customer" icon="🏢"/>
    </div>
    <pc-note type="warn">Confirm Void cancels the Sales Order. This is only allowed for submitted orders that have not started onboarding.</pc-note>
    <group>
      <group string="Sales Order">
        <field name="sale_order_id" readonly="1"/>
        <field name="customer_id" readonly="1"/>
        <field name="state" readonly="1"/>
      </group>
      <group string="Void Details">
        <field name="reason" readonly="state != 'draft'"/>
        <field name="remarks" readonly="state != 'draft'" placeholder="Why is this Sales Order being voided?"/>
        <field name="void_date" readonly="1"/>
        <field name="voided_on" readonly="1"/>
        <field name="voided_by_id" readonly="1"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.short.close"] = {
    "list": """<list string="Short Close" search_field="name,remarks" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="sale_order_id"/>
  <field name="customer_id"/>
  <field name="effective_date"/>
  <field name="unserved_days"/>
  <field name="state" widget="badge"/>
</list>""",
    "form": """<form string="Short Close" create_label="New Short Close">
  <header>
    <button name="action_submit" type="object" string="Submit for Approval" class="btn-primary" groups="padcareone.group_onboarding" invisible="state != 'draft'"/>
    <button name="action_approve" type="object" string="Approve" class="btn-primary" groups="padcareone.group_ceo" invisible="state != 'submitted'"/>
    <button name="action_reject" type="object" string="Reject" groups="padcareone.group_ceo" invisible="state != 'submitted'" prompt="Reason for rejecting this short close request"/>
    <button name="action_cancel" type="object" string="Cancel" groups="padcareone.group_onboarding" invisible="state != 'draft'"/>
    <field name="state" widget="statusbar" statusbar_visible="draft,submitted,approved"/>
  </header>
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Auto-generated reference"/></h1>
    </div>
    <div class="oe_button_box">
      <pc-stat model="padcare.sale.order" field="id" string="Sales Order" icon="🛒"/>
      <pc-stat model="padcare.customer" field="id" string="Customer" icon="🏢"/>
    </div>
    <pc-note type="warn">Short Close ends the contract before its natural end date. Only the CEO can approve or reject a submitted request.</pc-note>
    <group>
      <group string="Sales Order Contract">
        <field name="sale_order_id" readonly="1"/>
        <field name="customer_id" readonly="1"/>
        <field name="contract_start" readonly="1"/>
        <field name="contract_end" readonly="1"/>
      </group>
      <group string="Closure Request">
        <field name="effective_date" readonly="state != 'draft'"/>
        <field name="unserved_days" readonly="1"/>
        <field name="reason" readonly="state != 'draft'"/>
        <field name="remarks" readonly="state != 'draft'" placeholder="Context for the early closure request"/>
      </group>
    </group>
    <group>
      <group string="Approval">
        <field name="submitted_on" readonly="1"/>
        <field name="decision_remark" readonly="1"/>
        <field name="decided_on" readonly="1"/>
        <field name="decided_by_id" readonly="1"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

ACTIONS = {
    "padcareone.action_renewal_orders": ("Renewal Orders", "padcare.renewal.order", []),
    "padcareone.action_void_orders": ("Void Orders", "padcare.void.order", []),
    "padcareone.action_short_closes": ("Short Close", "padcare.short.close", []),
}
