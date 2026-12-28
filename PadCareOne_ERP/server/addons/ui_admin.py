"""View arches for Odoo-style administration: users, groups, ACLs, record rules, sequences."""

VIEWS = {}

VIEWS["res.users"] = {
    "list": """<list string="Users" search_field="name,login,email,job_title" default_order="name">
  <field name="login"/>
  <field name="name"/>
  <field name="email"/>
  <field name="job_title"/>
  <field name="role_summary"/>
  <field name="active" widget="boolean"/>
</list>""",
    "form": """<form string="User" create_label="New User">
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Full name"/></h1>
    </div>
    <group>
      <group string="Credentials">
        <field name="login" placeholder="e.g. jane.doe"/>
        <field name="password" widget="password" placeholder="Password (leave blank to keep current)"/>
        <field name="email" placeholder="name@padcareone.example"/>
        <field name="phone" placeholder="Phone"/>
        <field name="job_title" placeholder="Job position"/>
        <field name="active"/>
      </group>
      <group string="Access Groups">
        <field name="group_ids" widget="many2many"/>
        <field name="role_summary" readonly="1"/>
        <pc-note type="info">Users &amp; groups follow Odoo's security model (res.users / res.groups). Functional roles imply Internal User; the Administrator group can manage every record and setting.</pc-note>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["res.groups"] = {
    "list": """<list string="Access Groups" search_field="code,name,category" default_order="category, id">
  <field name="code" widget="badge"/>
  <field name="name"/>
  <field name="category"/>
  <field name="active" widget="boolean"/>
</list>""",
    "form": """<form string="Access Group" create_label="New Access Group">
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Group name"/></h1>
    </div>
    <group>
      <group string="Group">
        <field name="code" placeholder="x_custom.group_example"/>
        <field name="category" placeholder="PadCareOne / Roles"/>
        <field name="active"/>
        <field name="description" placeholder="What this group can do"/>
      </group>
      <group string="Implied Groups">
        <field name="implied_ids" widget="many2many"/>
        <field name="member_ids" readonly="1"/>
      </group>
    </group>
  </sheet>
  <chatter/>
</form>""",
}

VIEWS["ir.model.access"] = {
    "list": """<list string="Access Rights" search_field="model,name" default_order="model, id">
  <field name="model"/>
  <field name="group_id"/>
  <field name="name"/>
  <field name="perm_read" widget="boolean"/>
  <field name="perm_write" widget="boolean"/>
  <field name="perm_create" widget="boolean"/>
  <field name="perm_unlink" widget="boolean"/>
</list>""",
    "form": """<form string="Access Right" create_label="New Access Right">
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="e.g. padcare.logo · CS Team"/></h1>
    </div>
    <group>
      <group string="Model &amp; Group">
        <field name="model" placeholder="e.g. padcare.logo"/>
        <field name="group_id" placeholder="Select group"/>
      </group>
      <group string="Permissions">
        <field name="perm_read"/>
        <field name="perm_write"/>
        <field name="perm_create"/>
        <field name="perm_unlink"/>
        <pc-note type="info">ir.model.access grants model-level CRUD to a group (OR across the user's groups).</pc-note>
      </group>
    </group>
  </sheet>
</form>""",
}

VIEWS["ir.rule"] = {
    "list": """<list string="Record Rules" search_field="model,name" default_order="model, id">
  <field name="model"/>
  <field name="name"/>
  <field name="group_ids"/>
  <field name="perm_read" widget="boolean"/>
  <field name="perm_write" widget="boolean"/>
  <field name="active" widget="boolean"/>
</list>""",
    "form": """<form string="Record Rule" create_label="New Record Rule">
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Rule name"/></h1>
    </div>
    <group>
      <group string="Rule">
        <field name="model" placeholder="e.g. padcare.onboarding"/>
        <field name="group_ids" widget="many2many"/>
        <field name="active"/>
        <field name="is_global" readonly="1"/>
      </group>
      <group string="Permissions">
        <field name="perm_read"/>
        <field name="perm_write"/>
        <field name="perm_create"/>
        <field name="perm_unlink"/>
        <pc-note type="info">Domains are JSON condition lists, e.g. [["legal_approved", "=", true]]. Rules of different groups are OR-ed; a global rule is AND-ed with the others.</pc-note>
      </group>
      <group string="Domain">
        <field name="domain_force" placeholder='[["legal_approved", "=", true]]'/>
      </group>
    </group>
  </sheet>
</form>""",
}

VIEWS["ir.sequence"] = {
    "list": """<list string="Sequences" search_field="code,name" default_order="code">
  <field name="code"/>
  <field name="name"/>
  <field name="prefix"/>
  <field name="padding"/>
  <field name="next_number"/>
</list>""",
    "form": """<form string="Sequence" create_label="New Sequence">
  <sheet>
    <div class="oe_title">
      <h1><field name="name" placeholder="Sequence name"/></h1>
    </div>
    <group>
      <group string="Sequence">
        <field name="code"/>
        <field name="prefix" placeholder="e.g. LOGO-"/>
        <field name="suffix"/>
        <field name="padding"/>
        <field name="next_number"/>
      </group>
    </group>
  </sheet>
</form>""",
}

ACTIONS = {
    "padcareone.action_users": ("Users", "res.users", []),
    "padcareone.action_groups": ("Access Groups", "res.groups", []),
    "padcareone.action_acls": ("Access Rights", "ir.model.access", []),
    "padcareone.action_rules": ("Record Rules", "ir.rule", []),
    "padcareone.action_sequences": ("Sequences", "ir.sequence", []),
}
