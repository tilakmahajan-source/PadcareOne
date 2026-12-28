"""Odoo-style view arches for Customer Master and Sales Order."""

VIEWS = {}

VIEWS["padcare.customer"] = {
    "list": """<list string="Customer Master" search_field="name,code,industry,email" default_order="id desc">
  <field name="code" widget="badge"/>
  <field name="name"/>
  <field name="industry"/>
  <field name="customer_type"/>
  <field name="status" widget="badge"/>
  <field name="zoho_synced" widget="boolean"/>
</list>""",
    "form": """<form string="Customer" create_label="New Customer">
  <header>
    <button name="action_open_so_wizard" type="object" string="Create Sales Order" class="btn-primary" groups="padcareone.group_onboarding" invisible="not id"/>
    <field name="status" widget="statusbar" statusbar_visible="new,in_progress,onboarded"/>
  </header>
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Customer / Company name"/></h1>
      <field name="code" readonly="1" class="oe_code"/>
    </div>
    <div class="oe_button_box">
      <pc-stat model="padcare.sale.order" field="customer_id" string="Sales Orders" icon="🛒"/>
      <pc-stat model="padcare.onboarding" field="customer_id" string="Onboardings" icon="📋"/>
      <pc-stat model="padcare.agreement" field="customer_id" string="Agreements" icon="📄"/>
    </div>
    <group>
      <group string="Customer Identity">
        <field name="legal_name" placeholder="Legal entity name"/>
        <field name="logo_id" placeholder="Select Logo / Brand"/>
        <field name="ifm_id" placeholder="Select Client IFM"/>
        <field name="industry" placeholder="e.g. IT &amp; Software"/>
        <field name="customer_type"/>
        <field name="active"/>
      </group>
      <group string="Acquisition &amp; Sync">
        <field name="acquisition_type"/>
        <field name="acquisition_ref" placeholder="Existing customer / agreement reference" invisible="'Existing' not in (acquisition_type or '')"/>
        <field name="acquisition_notes" placeholder="Notes"/>
        <field name="zoho_synced" readonly="1"/>
      </group>
    </group>
    <group>
      <group string="Primary Contact">
        <field name="contact_name" placeholder="Full name"/>
        <field name="contact_designation" placeholder="Designation"/>
        <field name="email" placeholder="name@company.example"/>
        <field name="phone" placeholder="10-digit phone"/>
      </group>
      <group string="Onboarding POC">
        <field name="poc_name" placeholder="POC name"/>
        <field name="poc_designation" placeholder="POC designation"/>
        <field name="poc_email" placeholder="poc@company.example"/>
        <field name="poc_phone" placeholder="10-digit phone"/>
      </group>
    </group>
    <notebook>
      <page string="Address" name="address">
        <group>
          <group string="Billing Address">
            <field name="address_mode"/>
            <field name="address_id" placeholder="Select validated registry address" invisible="address_mode != 'existing'"/>
            <field name="street" placeholder="Address line 1" invisible="address_mode == 'existing'"/>
            <field name="street2" placeholder="Address line 2" invisible="address_mode == 'existing'"/>
            <field name="city" placeholder="City" invisible="address_mode == 'existing'"/>
            <field name="state" invisible="address_mode == 'existing'"/>
            <field name="zip" placeholder="6-digit PIN code" invisible="address_mode == 'existing'"/>
            <field name="address_validated" invisible="address_mode == 'existing'"/>
          </group>
          <group string="GST Details">
            <field name="gst_billing" placeholder="15-character GSTIN"/>
            <field name="gst_same_as_billing"/>
            <field name="gst_shipping" placeholder="Shipping GSTIN" invisible="gst_same_as_billing"/>
            <field name="gst_treatment"/>
          </group>
        </group>
      </page>
      <page string="Site &amp; POC" name="site">
        <group>
          <group string="Primary Site">
            <field name="site_name" placeholder="Site name"/>
            <field name="site_address" placeholder="Site address"/>
            <field name="site_city" placeholder="Site city"/>
            <field name="site_state"/>
            <field name="site_pincode" placeholder="Site PIN code"/>
          </group>
          <group string="Site POC">
            <field name="site_poc_name" placeholder="Site POC name"/>
            <field name="site_poc_phone" placeholder="10-digit phone"/>
          </group>
        </group>
      </page>
      <page string="Documents" name="documents">
        <pc-attachments res_field="customer_doc" label="Customer Documents" kinds="KYC|GST|PAN|Agreement|Other"/>
      </page>
    </notebook>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.sale.order"] = {
    "list": """<list string="Sales Order Master" search_field="name,po_number,invoice_email" default_order="id desc">
  <field name="name" widget="badge"/>
  <field name="customer_id"/>
  <field name="po_status" widget="badge"/>
  <field name="state" widget="badge"/>
  <field name="contract_start"/>
  <field name="months"/>
  <field name="amount_total" widget="monetary"/>
  <field name="zoho_synced" widget="boolean"/>
</list>""",
    "form": """<form string="Sales Order" create_label="New Sales Order">
  <header>
    <button name="action_start_onboarding" type="object" string="Start Onboarding" class="btn-primary" groups="padcareone.group_onboarding" invisible="state != 'submitted'"/>
    <button name="action_create_void" type="object" string="Void Order" class="btn-secondary" groups="padcareone.group_onboarding" invisible="state != 'submitted'"/>
    <button name="action_open_onboarding" type="object" string="Open Onboarding" class="btn-primary" invisible="state == 'submitted' or state == 'cancelled'"/>
    <button name="action_create_renewal" type="object" string="Create Renewal" class="btn-primary" groups="padcareone.group_onboarding" invisible="state != 'onboarded'"/>
    <button name="action_create_short_close" type="object" string="Short Close" class="btn-secondary" groups="padcareone.group_onboarding" invisible="state != 'onboarded'"/>
    <field name="state" widget="statusbar" statusbar_visible="submitted,onboarding,onboarded,short_closed"/>
  </header>
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Auto-generated reference"/></h1>
      <span class="oe_badge_line"><field name="po_status" widget="badge" readonly="1"/></span>
    </div>
    <div class="oe_button_box">
      <pc-stat model="padcare.onboarding" field="sale_order_id" string="Onboarding" icon="📋"/>
      <pc-stat model="padcare.customer" field="id" string="Customer" icon="🏢"/>
      <pc-stat model="padcare.renewal.order" field="base_order_id" string="Renewals" icon="♻️"/>
      <pc-stat model="padcare.void.order" field="sale_order_id" string="Void Orders" icon="⛔"/>
      <pc-stat model="padcare.short.close" field="sale_order_id" string="Short Close" icon="✂️"/>
    </div>
    <group>
      <group string="Customer &amp; PO">
        <field name="customer_id" readonly="state != 'submitted'" placeholder="Select customer"/>
        <field name="po_received" readonly="state != 'submitted'"/>
        <field name="po_number" readonly="state != 'submitted'" placeholder="Customer PO number" invisible="not po_received"/>
        <field name="po_date" readonly="state != 'submitted'" invisible="not po_received"/>
        <field name="po_amount" widget="monetary" readonly="state != 'submitted'" invisible="not po_received"/>
        <field name="payment_terms" readonly="state != 'submitted'"/>
      </group>
      <group string="Invoice &amp; GST">
        <field name="invoice_email" readonly="state != 'submitted'" placeholder="accounts@customer.example"/>
        <field name="cc_email" readonly="state != 'submitted'" placeholder="Optional CC email"/>
        <field name="place_of_supply" readonly="state != 'submitted'"/>
        <field name="gst_rate" readonly="state != 'submitted'"/>
        <field name="reverse_charge" readonly="state != 'submitted'"/>
        <field name="zoho_synced" readonly="1"/>
      </group>
      <group string="Contract Period">
        <field name="contract_start" readonly="state != 'submitted'"/>
        <field name="months" readonly="state != 'submitted'"/>
        <field name="contract_end" readonly="1"/>
        <field name="submitted_on" readonly="1"/>
        <field name="is_renewal" readonly="1" invisible="not is_renewal"/>
        <field name="renewal_of_id" readonly="1" invisible="not renewal_of_id"/>
      </group>
      <group string="Totals">
        <field name="amount_untaxed" widget="monetary" readonly="1"/>
        <field name="amount_tax" widget="monetary" readonly="1"/>
        <field name="amount_total" widget="monetary" readonly="1" class="oe_total"/>
      </group>
    </group>
    <notebook>
      <page string="Order Lines" name="lines">
        <pc-so-lines/>
      </page>
      <page string="Sub-site Division" name="subsites">
        <pc-allocations/>
      </page>
      <page string="Documents" name="documents">
        <pc-attachments res_field="so_doc" label="Sales Order Documents" kinds="PO|Email|Other"/>
      </page>
    </notebook>
  </sheet>
  <chatter/>
</form>""",
}

ACTIONS = {
    "padcareone.action_customers": ("Customer Master", "padcare.customer", []),
    "padcareone.action_sale_orders": ("Sales Order Master", "padcare.sale.order", []),
}
