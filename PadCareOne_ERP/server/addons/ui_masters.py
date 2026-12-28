"""Odoo-style view arches for PadCareOne masters: Logo, IFM, Address, Product, Agreement."""

VIEWS = {}

VIEWS["padcare.logo"] = {
    "list": """<list string="Logo Master" search_field="name,code,industry" default_order="id desc">
  <field name="code" widget="badge"/>
  <field name="name"/>
  <field name="industry"/>
  <field name="account_manager_id"/>
  <field name="status" widget="badge"/>
  <field name="version"/>
</list>""",
    "form": """<form string="Logo" create_label="New Logo / Brand">
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="e.g. NovaTech Systems"/></h1>
      <field name="code" readonly="1" class="oe_code"/>
    </div>
    <group>
      <group string="Brand Details">
        <field name="version" placeholder="v1"/>
        <field name="industry" placeholder="e.g. IT &amp; Software"/>
        <field name="account_manager_id" placeholder="Select Account Manager"/>
        <field name="status"/>
      </group>
      <group string="Notes">
        <field name="notes" placeholder="Brand notes, contracts, history…"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.ifm"] = {
    "list": """<list string="Client IFM Master" search_field="name,code,email,region" default_order="id desc">
  <field name="code" widget="badge"/>
  <field name="name"/>
  <field name="logo_id"/>
  <field name="email"/>
  <field name="region"/>
  <field name="phone"/>
</list>""",
    "form": """<form string="Client IFM" create_label="New Client IFM">
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="e.g. NovaTech IFM Services"/></h1>
      <field name="code" readonly="1" class="oe_code"/>
    </div>
    <group>
      <group string="IFM Details">
        <field name="logo_id" placeholder="Select Logo / Brand"/>
        <field name="email" placeholder="ifm.manager@company.example"/>
        <field name="region" placeholder="e.g. West India"/>
        <field name="phone" placeholder="10-digit phone"/>
      </group>
      <group string="Notes">
        <field name="notes" placeholder="IFM scope & notes"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.address"] = {
    "list": """<list string="Address Registry" search_field="code,label,city,pincode" default_order="id desc">
  <field name="code" widget="badge"/>
  <field name="label"/>
  <field name="line1"/>
  <field name="line2"/>
  <field name="city"/>
  <field name="state"/>
  <field name="pincode"/>
  <field name="validated"/>
</list>""",
    "form": """<form string="Registry Address" create_label="New Registry Address">
  <header>
    <button name="action_validate" type="object" string="Validate Address" class="btn-primary" invisible="validated"/>
  </header>
  <sheet>
    <div class="oe_title">
      <h1><field name="label" placeholder="e.g. NovaTech — Billing, Pune"/></h1>
      <field name="code" readonly="1" class="oe_code"/>
    </div>
    <group>
      <group string="Address">
        <field name="line1" placeholder="Plot / Street / Building"/>
        <field name="line2" placeholder="Landmark / Area"/>
        <field name="city" placeholder="City"/>
        <field name="state"/>
        <field name="pincode" placeholder="6-digit PIN code"/>
      </group>
      <group string="Registry Info">
        <field name="validated" readonly="1"/>
        <pc-note type="info">Registry addresses are reused by the Customer wizard (Existing address path). Validated addresses are selectable in the wizard.</pc-note>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.product"] = {
    "list": """<list string="Product Master" search_field="code,name,category" default_order="id desc">
  <field name="code" widget="badge"/>
  <field name="name"/>
  <field name="category"/>
  <field name="billing_type" widget="badge"/>
  <field name="default_rate" widget="monetary"/>
  <field name="active" widget="boolean"/>
</list>""",
    "form": """<form string="Product" create_label="New Product">
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="e.g. Sanitary Pad Disposal Bin"/></h1>
      <field name="code" readonly="1" class="oe_code"/>
    </div>
    <group>
      <group string="Billing">
        <field name="category" placeholder="e.g. Rental Hardware"/>
        <field name="billing_type"/>
        <field name="default_rate" widget="monetary"/>
        <field name="active"/>
      </group>
      <group string="Description">
        <field name="description" placeholder="Product / service description"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["padcare.agreement"] = {
    "list": """<list string="Agreement Master" search_field="code,name,scope" default_order="id desc">
  <field name="code" widget="badge"/>
  <field name="name"/>
  <field name="customer_id"/>
  <field name="agreement_type" widget="badge"/>
  <field name="base_agreement_id"/>
  <field name="start_date"/>
  <field name="end_date"/>
  <field name="state" widget="badge"/>
</list>""",
    "form": """<form string="Agreement" create_label="New Agreement">
  <header>
    <field name="state" widget="statusbar" statusbar_visible="draft,active,expired"/>
  </header>
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Agreement title"/></h1>
      <field name="code" placeholder="Auto-generated if left empty" class="oe_code"/>
    </div>
    <group>
      <group string="Agreement">
        <field name="customer_id" placeholder="Select customer"/>
        <field name="agreement_type"/>
        <field name="base_agreement_id" invisible="agreement_type != 'amendment'"/>
        <field name="signed_on"/>
        <field name="state"/>
      </group>
      <group string="Validity">
        <field name="start_date"/>
        <field name="end_date"/>
        <field name="onboarding_id" readonly="1" placeholder="Linked onboarding"/>
        <pc-note type="info">Legal approvals generate agreements automatically: new master agreements use AGR-YYYYMM_&lt;LOGO&gt;_NNNNN, amendments use AMD-NNNN.</pc-note>
      </group>
      <group string="Scope">
        <field name="scope" placeholder="Scope of services covered by this agreement"/>
      </group>
      <group string="Notes">
        <field name="notes" placeholder="Internal notes"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

ACTIONS = {
    "padcareone.action_logos": ("Logo Master", "padcare.logo", []),
    "padcareone.action_ifms": ("Client IFMs", "padcare.ifm", []),
    "padcareone.action_addresses": ("Address Registry", "padcare.address", []),
    "padcareone.action_products": ("Product Master", "padcare.product", []),
    "padcareone.action_agreements": ("Agreement Master", "padcare.agreement", []),
}
