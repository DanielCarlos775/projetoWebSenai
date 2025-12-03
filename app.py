import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SelectField, SubmitField, DateField, SelectMultipleField
from wtforms.validators import DataRequired, Email, Length
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user

# Criar aplicação Flask
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'troque_esta_chave_em_producao')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///agrovale.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login = LoginManager(app)
login.login_view = 'login'

# ---------------------------
# Models
# ---------------------------
responsaveis = db.Table('responsaveis',
    db.Column('usuario_id', db.Integer, db.ForeignKey('usuario.id'), primary_key=True),
    db.Column('maquina_id', db.Integer, db.ForeignKey('maquina.id'), primary_key=True)
)

class Usuario(UserMixin, db.Model):
    __tablename__ = 'usuario'
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    cargo = db.Column(db.String(80), nullable=False)
    setor = db.Column(db.String(80), nullable=False)
    senha_hash = db.Column(db.String(256), nullable=False)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)

    maquinas = db.relationship('Maquina', secondary=responsaveis, back_populates='responsaveis')

    def set_senha(self, senha):
        self.senha_hash = generate_password_hash(senha)

    def check_senha(self, senha):
        return check_password_hash(self.senha_hash, senha)

    def get_id(self):
        return str(self.id)

class Maquina(db.Model):
    __tablename__ = 'maquina'
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(140), nullable=False)
    codigo_identificacao = db.Column(db.String(80), unique=True, nullable=False)
    setor = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(30), nullable=False)
    data_aquisicao = db.Column(db.Date, nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)

    responsaveis = db.relationship('Usuario', secondary=responsaveis, back_populates='maquinas')


# ---------------------------
# Forms
# ---------------------------
class LoginForm(FlaskForm):
    # usar validação menos rígida para permitir domínios locais (.local) em dev
    email = StringField('E-mail', validators=[DataRequired(), Length(min=3, max=150)])
    senha = PasswordField('Senha', validators=[DataRequired()])
    submit = SubmitField('Entrar')

class UsuarioForm(FlaskForm):
    nome = StringField('Nome', validators=[DataRequired(), Length(min=2)])
    # para criação/edição de usuários internas, aceitar também formatos locais
    email = StringField('E-mail', validators=[DataRequired(), Length(min=3, max=150)])
    cargo = SelectField('Cargo', choices=[('Administrador','Administrador'),('Gestor','Gestor'),('Operador','Operador')])
    setor = StringField('Setor', validators=[DataRequired()])
    senha = PasswordField('Senha (use apenas para criar/alterar)', validators=[])
    submit = SubmitField('Salvar')

class MaquinaForm(FlaskForm):
    nome = StringField('Nome', validators=[DataRequired()])
    codigo_identificacao = StringField('Código de identificação', validators=[DataRequired()])
    setor = SelectField('Setor', choices=[('Plantio','Plantio'),('Colheita','Colheita'),('Irrigação','Irrigação')])
    status = SelectField('Status', choices=[('Ativo','Ativo'),('Manutenção','Manutenção'),('Inativo','Inativo')])
    data_aquisicao = DateField('Data de aquisição (AAAA-MM-DD)', format='%Y-%m-%d', validators=[], default=None)
    responsaveis_field = SelectMultipleField('Responsáveis (Ctrl/Shift + clique para múltipla seleção)', coerce=int)
    submit = SubmitField('Salvar')


# ---------------------------
# Login loader
# ---------------------------
@login.user_loader
def load_user(user_id):
    return Usuario.query.get(int(user_id))


# ---------------------------
# Helpers de autorização simples
# ---------------------------
def admin_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for('login'))
        if current_user.cargo != 'Administrador':
            flash('Acesso negado: apenas administradores.', 'danger')
            return redirect(url_for('dashboard' if current_user.is_authenticated else 'home'))
        return fn(*args, **kwargs)
    return wrapper


# ---------------------------
# Rotas Públicas
# ---------------------------
@app.route('/')
def home():
    return render_template('index.html')

@app.route('/sobre')
def sobre():
    return render_template('sobre.html')

@app.route('/contato', methods=['GET','POST'])
def contato():
    if request.method == 'POST':
        flash('Mensagem enviada! (simulação)', 'success')
        return redirect(url_for('contato'))
    return render_template('contato.html')


# Rota pública de cadastro (substitui antiga lista em memória)
@app.route('/cadastro', methods=['GET'])
def cadastro_publico():
    # exibe formulário público simples (template deve postar para /cadastrar-usuario)
    return render_template('cadastro.html')


@app.route('/cadastrar-usuario', methods=['POST'])
def cadastrar_usuario_publico():
    nome = request.form.get("usuario", "").strip()
    email = request.form.get("email", "").strip()
    senha = request.form.get("senha", "")

    if not nome or not email or not senha:
        flash("Preencha todos os campos.", "danger")
        return redirect(url_for('cadastro_publico'))

    if Usuario.query.filter_by(email=email).first():
        flash("E-mail já cadastrado.", "warning")
        return redirect(url_for('cadastro_publico'))

    u = Usuario(nome=nome, email=email, cargo='Operador', setor='Geral')
    u.set_senha(senha)
    db.session.add(u)
    db.session.commit()

    flash("Usuário cadastrado com sucesso.", "success")
    return redirect(url_for('login'))


# ---------------------------
# Autenticação
# ---------------------------
""" @app.route('/login', methods=['GET','POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = LoginForm()
    if form.validate_on_submit():
        user = Usuario.query.filter_by(email=form.email.data).first()
        if user and user.check_senha(form.senha.data):
            login_user(user)
            flash('Login realizado com sucesso.', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('E-mail ou senha incorretos.', 'danger')
            return redirect(url_for('login'))
    return render_template('login.html', form=form) """

@app.route('/login', methods=['GET','POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = LoginForm()

    # DEBUG: registrar quando o formulário é submetido
    if form.is_submitted():
        app.logger.debug("Login POST recebido. form.email: %s", form.email.data)
        # mostrar token CSRF (pode ser None)
        try:
            csrf_val = getattr(form, "csrf_token").data
        except Exception:
            csrf_val = "<sem csrf_token>"
        app.logger.debug("CSRF token (len): %s", None if csrf_val is None else len(str(csrf_val)))
        app.logger.debug("Form errors before validate: %s", form.errors)

    # tentar validar
    valid = form.validate_on_submit()
    app.logger.debug("validate_on_submit() -> %s", valid)
    if not valid and form.is_submitted():
        app.logger.debug("Form errors after validate: %s", form.errors)

    if valid:
        user = Usuario.query.filter_by(email=form.email.data).first()
        app.logger.debug("Encontrado user? %s", bool(user))
        if user:
            app.logger.debug("User.hash len: %d", len(user.senha_hash or ""))
            ok = user.check_senha(form.senha.data)
            app.logger.debug("check_senha -> %s", ok)
        if user and user.check_senha(form.senha.data):
            login_user(user)
            flash('Login realizado com sucesso.', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('E-mail ou senha incorretos.', 'danger')
            return redirect(url_for('login'))

    return render_template('login.html', form=form)



@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Você saiu da sessão.', 'info')
    return redirect(url_for('home'))


# ---------------------------
# Dashboard (apenas logados)
# ---------------------------
@app.route('/dashboard')
@login_required
def dashboard():
    total_usuarios = Usuario.query.count()
    total_maquinas = Maquina.query.count()
    maquinas_em_manut = Maquina.query.filter_by(status='Manutenção').count()
    return render_template('dashboard.html', total_usuarios=total_usuarios,
                           total_maquinas=total_maquinas, maquinas_em_manut=maquinas_em_manut)


# ---------------------------
# Módulo Usuários (CRUD)
# ---------------------------
@app.route('/usuarios')
@login_required
def lista_usuarios():
    usuarios = Usuario.query.order_by(Usuario.nome).all()
    return render_template('usuarios.html', usuarios=usuarios)

@app.route('/usuario/novo', methods=['GET','POST'])
@login_required
@admin_required
def novo_usuario():
    form = UsuarioForm()
    if form.validate_on_submit():
        if Usuario.query.filter_by(email=form.email.data).first():
            flash('E-mail já cadastrado.', 'warning')
            return redirect(url_for('novo_usuario'))
        u = Usuario(nome=form.nome.data, email=form.email.data, cargo=form.cargo.data, setor=form.setor.data)
        if form.senha.data:
            u.set_senha(form.senha.data)
        else:
            u.set_senha('AgroVale@123')
        db.session.add(u)
        db.session.commit()
        flash('Usuário criado.', 'success')
        return redirect(url_for('lista_usuarios'))
    return render_template('usuario_form.html', form=form, title='Novo Usuário')

@app.route('/usuario/<int:usuario_id>/editar', methods=['GET','POST'])
@login_required
@admin_required
def editar_usuario(usuario_id):
    u = Usuario.query.get_or_404(usuario_id)
    form = UsuarioForm(obj=u)
    if form.validate_on_submit():
        existing = Usuario.query.filter(Usuario.email==form.email.data, Usuario.id!=u.id).first()
        if existing:
            flash('E-mail já em uso por outro usuário.', 'warning')
            return redirect(url_for('editar_usuario', usuario_id=u.id))
        u.nome = form.nome.data
        u.email = form.email.data
        u.cargo = form.cargo.data
        u.setor = form.setor.data
        if form.senha.data:
            u.set_senha(form.senha.data)
        db.session.commit()
        flash('Usuário atualizado.', 'success')
        return redirect(url_for('lista_usuarios'))
    return render_template('usuario_form.html', form=form, title='Editar Usuário')

@app.route('/usuario/<int:usuario_id>/excluir', methods=['POST'])
@login_required
@admin_required
def excluir_usuario(usuario_id):
    if current_user.id == usuario_id:
        flash('Você não pode excluir o próprio usuário.', 'danger')
        return redirect(url_for('lista_usuarios'))
    u = Usuario.query.get_or_404(usuario_id)
    # remover associações
    for m in list(u.maquinas):
        m.responsaveis.remove(u)
    db.session.delete(u)
    db.session.commit()
    flash('Usuário excluído.', 'info')
    return redirect(url_for('lista_usuarios'))

@app.route('/usuario/<int:usuario_id>/reset_senha', methods=['POST'])
@login_required
@admin_required
def reset_senha(usuario_id):
    u = Usuario.query.get_or_404(usuario_id)
    nova = 'AgroVale@123'
    u.set_senha(nova)
    db.session.commit()
    flash(f'Senha do usuário redefinida para padrão: {nova}', 'info')
    return redirect(url_for('lista_usuarios'))


# ---------------------------
# Módulo Máquinas (CRUD)
# ---------------------------
@app.route('/maquinas')
@login_required
def lista_maquinas():
    maquinas = Maquina.query.order_by(Maquina.nome).all()
    return render_template('maquinas.html', maquinas=maquinas)

@app.route('/maquina/nova', methods=['GET','POST'])
@login_required
def nova_maquina():
    form = MaquinaForm()
    form.responsaveis_field.choices = [(u.id, f"{u.nome} ({u.setor})") for u in Usuario.query.order_by(Usuario.nome)]
    if form.validate_on_submit():
        if Maquina.query.filter_by(codigo_identificacao=form.codigo_identificacao.data).first():
            flash('Código de identificação já em uso.', 'warning')
            return redirect(url_for('nova_maquina'))
        m = Maquina(
            nome=form.nome.data,
            codigo_identificacao=form.codigo_identificacao.data,
            setor=form.setor.data,
            status=form.status.data,
            data_aquisicao=form.data_aquisicao.data
        )
        for uid in form.responsaveis_field.data:
            u = Usuario.query.get(uid)
            if u:
                m.responsaveis.append(u)
        db.session.add(m)
        db.session.commit()
        flash('Máquina cadastrada.', 'success')
        return redirect(url_for('lista_maquinas'))
    return render_template('maquina_form.html', form=form, title='Nova Máquina')

@app.route('/maquina/<int:maquina_id>/editar', methods=['GET','POST'])
@login_required
def editar_maquina(maquina_id):
    m = Maquina.query.get_or_404(maquina_id)
    form = MaquinaForm(obj=m)
    form.responsaveis_field.choices = [(u.id, f"{u.nome} ({u.setor})") for u in Usuario.query.order_by(Usuario.nome)]
    if request.method == 'GET':
        form.responsaveis_field.data = [u.id for u in m.responsaveis]
    if form.validate_on_submit():
        existing = Maquina.query.filter(Maquina.codigo_identificacao==form.codigo_identificacao.data, Maquina.id!=m.id).first()
        if existing:
            flash('Código de identificação já em uso por outra máquina.', 'warning')
            return redirect(url_for('editar_maquina', maquina_id=m.id))
        m.nome = form.nome.data
        m.codigo_identificacao = form.codigo_identificacao.data
        m.setor = form.setor.data
        m.status = form.status.data
        m.data_aquisicao = form.data_aquisicao.data
        m.responsaveis = []
        for uid in form.responsaveis_field.data:
            u = Usuario.query.get(uid)
            if u:
                m.responsaveis.append(u)
        db.session.commit()
        flash('Máquina atualizada.', 'success')
        return redirect(url_for('lista_maquinas'))
    return render_template('maquina_form.html', form=form, title='Editar Máquina')

@app.route('/maquina/<int:maquina_id>/excluir', methods=['POST'])
@login_required
def excluir_maquina(maquina_id):
    m = Maquina.query.get_or_404(maquina_id)
    db.session.delete(m)
    db.session.commit()
    flash('Máquina excluída.', 'info')
    return redirect(url_for('lista_maquinas'))


# ---------------------------
# Inicialização DB e usuário admin padrão (executar uma vez)
# ---------------------------
@app.cli.command('initdb')
def initdb_command():
    db.create_all()
    if not Usuario.query.filter_by(email='admin@agrovale.local').first():
        admin = Usuario(nome='Admin AgroVale', email='admin@agrovale.local', cargo='Administrador', setor='TI')
        admin.set_senha('Admin@123')
        db.session.add(admin)
        db.session.commit()
        print('Admin criado: admin@agrovale.local / Admin@123')
    else:
        print('Admin já existe.')
    print('Banco inicializado.')


# ---------------------------
# Run
# ---------------------------
if __name__ == "__main__":
    #app.run(debug=True)
    app.run(debug=True, host="0.0.0.0",port="5000")
