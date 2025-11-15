import os
import json
import requests
import fitz  # PyMuPDF
from pathlib import Path
from PIL import Image
import numpy as np
import easyocr
import re
import shutil
from datetime import datetime
import cx_Oracle
import time
import traceback
from dotenv import load_dotenv

# Carrega variáveis de ambiente do arquivo .env
load_dotenv()

class ProcessadorPDFIA:
    def __init__(self):
        self.api_key = os.getenv('GROQ_API_KEY')
        self.url = os.getenv('GROQ_URL', 'https://api.groq.com/openai/v1/chat/completions')
        self.modelo = os.getenv('GROQ_MODEL', 'llama-3.1-8b-instant')
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        self.pasta_pdf = os.getenv('PASTA_PDF')
        self.pasta_nao_processados = os.getenv('PASTA_NAO_PROCESSADOS')
        self.pasta_duplicados = os.getenv('PASTA_DUPLICADOS')
        self.pasta_incompletos = os.getenv('PASTA_INCOMPLETOS')
        self.pasta_destino_base = os.getenv('PASTA_DESTINO_BASE')
        
        # Configurar LOGS - tenta rede, se falhar usa local
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # Tenta criar na rede primeiro
        try:
            self.pasta_logs = os.getenv('PASTA_LOGS_REDE', 'logs')
            os.makedirs(self.pasta_logs, exist_ok=True)
            self.log_file = os.path.join(self.pasta_logs, f"log_{timestamp}.txt")
            # Teste de escrita
            with open(self.log_file, "w", encoding="utf-8") as f:
                f.write("")
            print(f"[LOG] Arquivo de log criado na REDE: {self.log_file}")
        except Exception as e:
            # Se falhar, usa pasta local
            print(f"[AVISO] Não foi possível criar log na rede: {e}")
            self.pasta_logs = os.getenv('PASTA_LOGS_LOCAL', r'C:\Robo_nf_ti\Robo2.0\logs')
            os.makedirs(self.pasta_logs, exist_ok=True)
            self.log_file = os.path.join(self.pasta_logs, f"log_{timestamp}.txt")
            print(f"[LOG] Arquivo de log criado LOCALMENTE: {self.log_file}")
        
        # Escreve cabeçalho do log
        self._escrever_cabecalho()
        
        self.ip_oracle = os.getenv('ORACLE_IP')
        self.porta_oracle = int(os.getenv('ORACLE_PORT', 1521))
        self.service_name = os.getenv('ORACLE_SERVICE_NAME')
        self.usuario_oracle = os.getenv('ORACLE_USER')
        self.senha_oracle = os.getenv('ORACLE_PASSWORD')
        self.dsn = cx_Oracle.makedsn(self.ip_oracle, self.porta_oracle, service_name=self.service_name)
        
        self.cnpj_rohden = {
            "75853168000149": "RAM",
            "75853168000734": "RES",
            "05959604000183": "RV",
            "05959604000264": "RVF",
            "01735959000138": "RPP",
            "75853168000491": "RAMF4"
        }
        
        self.nome_para_filial = {
            "salete": "RAM",
            "taio": "RV",
            "pouso redondo": "RPP"
        }
        
        self.meses_portugues = [
            "janeiro", "fevereiro", "março", "abril", "maio", "junho",
            "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"
        ]
        
        self.log("=" * 80)
        self.log("ROBÔ DE PROCESSAMENTO DE NOTAS FISCAIS INICIADO")
        self.log("=" * 80)
        self.log(f"Arquivo de log: {self.log_file}")
        self.log(f"Data/Hora: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
        self.log("=" * 80)
        
        self.log("Inicializando OCR...")
        self.reader = easyocr.Reader(['pt'], gpu=False)
        self.log("OCR inicializado!")
    
    def _escrever_cabecalho(self):
        """Escreve o cabeçalho inicial do log"""
        try:
            with open(self.log_file, "w", encoding="utf-8") as f:
                f.write("=" * 80 + "\n")
                f.write("LOG DE PROCESSAMENTO DE NOTAS FISCAIS\n")
                f.write("=" * 80 + "\n")
                f.write(f"Data/Hora de início: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n")
                f.write(f"Arquivo: {self.log_file}\n")
                f.write("=" * 80 + "\n\n")
        except Exception as e:
            print(f"ERRO ao escrever cabeçalho do log: {e}")
    
    def log(self, mensagem):
        """Escreve no log e no console - GARANTE que salva no arquivo"""
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        log_msg = f"[{timestamp}] {mensagem}"
        
        # Exibe no console
        print(log_msg)
        
        # Salva no arquivo COM FLUSH para garantir
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(log_msg + "\n")
                f.flush()  # Força a gravação imediata
                os.fsync(f.fileno())  # Garante que foi escrito no disco
        except Exception as e:
            print(f"!!! ERRO ao escrever no log: {e}")
            # Tenta criar log local de emergência
            try:
                log_emergencia = f"C:\\Robo_nf_ti\\Robo2.0\\log_emergencia_{datetime.now().strftime('%Y%m%d')}.txt"
                with open(log_emergencia, "a", encoding="utf-8") as f:
                    f.write(f"{log_msg} | ERRO ORIGINAL: {e}\n")
            except:
                pass
    
    def limpar_cnpj(self, cnpj):
        """Remove pontuação do CNPJ"""
        return re.sub(r'\D', '', cnpj)
    
    def extrair_cnpjs_do_texto(self, texto):
        """Extrai todos os CNPJs do texto"""
        padrao = r'\d{2}[\.\s]?\d{3}[\.\s]?\d{3}[\/\s]?\d{4}[\-\s]?\d{2}'
        cnpjs_encontrados = re.findall(padrao, texto)
        cnpjs_limpos = [self.limpar_cnpj(cnpj) for cnpj in cnpjs_encontrados]
        return cnpjs_limpos
    
    def pegar_todos_pdfs(self):
        """Pega TODOS os arquivos PDF da pasta"""
        try:
            pdfs = list(Path(self.pasta_pdf).glob("*.pdf"))
            self.log(f"Total de PDFs encontrados: {len(pdfs)}")
            return pdfs
        except Exception as e:
            self.log(f"ERRO ao buscar PDFs: {e}")
            return []
    
    def extrair_texto_primeira_pagina(self, caminho_pdf):
        """Extrai o texto da primeira página do PDF usando OCR se necessário"""
        try:
            doc = fitz.open(caminho_pdf)
            
            if doc.is_encrypted:
                self.log(f"PDF criptografado: {caminho_pdf.name}. Tentando desbloquear...")
                doc.authenticate(os.getenv('PDF_PASSWORD', '7585'))
            
            if len(doc) == 0:
                self.log(f"PDF sem páginas: {caminho_pdf.name}")
                return None
            
            primeira_pagina = doc[0]
            texto = primeira_pagina.get_text()
            
            if not texto or len(texto.strip()) < 50:
                self.log(f"PDF sem texto extraível. Usando OCR em: {caminho_pdf.name}")
                pixmap = primeira_pagina.get_pixmap(dpi=300)
                img = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
                img_array = np.array(img)
                
                resultado_ocr = self.reader.readtext(img_array, detail=0, paragraph=True)
                texto = "\n".join(resultado_ocr)
            
            doc.close()
            self.log(f"Texto extraído: {len(texto)} caracteres")
            return texto
            
        except Exception as e:
            self.log(f"ERRO ao extrair texto de {caminho_pdf.name}: {e}")
            return None
    
    def identificar_filial_rohden(self, texto):
        """Identifica qual FILIAL DA ROHDEN é o tomador/destinatário"""
        cnpjs_encontrados = self.extrair_cnpjs_do_texto(texto)
        
        for cnpj in cnpjs_encontrados:
            if cnpj in self.cnpj_rohden:
                filial = self.cnpj_rohden[cnpj]
                self.log(f"Filial identificada: {filial} (CNPJ: {cnpj})")
                return filial
        
        texto_lower = texto.lower()
        for nome, filial in self.nome_para_filial.items():
            if nome in texto_lower:
                self.log(f"Filial identificada por nome: {filial}")
                return filial
        
        self.log("Filial não identificada")
        return "NAO_IDENTIFICADA"
    
    def normalizar_fornecedor(self, fornecedor):
        """Normaliza o nome do fornecedor"""
        if not fornecedor:
            return fornecedor
        
        fornecedor_lower = fornecedor.lower()
        
        mapeamento = {
            'unifique': 'UNIFIQUE TELECOMUNICACOES SA',
            'locaweb': 'LOCAWEB SERVICOS DE INTERNET SA',
            'tim': 'TIM S.A.',
            'claro': 'CLARO S.A.',
            'vivo': 'VIVO S.A.',
            'oi': 'OI S.A.',
            'adobe': 'ADOBE SYSTEMS SOFTWARE IRELAND LTD',
            'microsoft': 'MICROSOFT IRELAND OPERATIONS LIMITED',
            'google': 'GOOGLE IRELAND LIMITED',
            'amazon': 'AMAZON WEB SERVICES',
        }
        
        for chave, nome_correto in mapeamento.items():
            if chave in fornecedor_lower:
                if fornecedor != nome_correto:
                    self.log(f"Fornecedor normalizado: '{fornecedor}' -> '{nome_correto}'")
                return nome_correto
        
        return fornecedor
    
    def enviar_para_ia(self, texto, tentativa=1, max_tentativas=5):
        """Envia o texto para a IA com retry automático"""
        try:
            prompt = f"""
Analise o texto de uma nota fiscal e extraia APENAS estas informações em formato JSON:

- fornecedor: nome COMPLETO da EMPRESA fornecedora
- data_emissao: data de emissão no formato dd-mm-yyyy
- data_vencimento: data de vencimento no formato dd-mm-yyyy (se não houver, coloque null)
- valor_nf: valor TOTAL da nota fiscal (apenas números e vírgula, ex: 1234,56)
- numero_nf: APENAS o NÚMERO da nota fiscal (apenas dígitos, ex: 12345; se não houver, use 0, SEM texto ou descrições)

Retorne APENAS o JSON válido, sem texto adicional.

Texto:
{texto[:3000]}

JSON:
"""
            
            payload = {
                "model": self.modelo,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "max_tokens": 600
            }
            
            response = requests.post(self.url, headers=self.headers, json=payload, timeout=30)
            
            if response.status_code == 429:
                if tentativa <= max_tentativas:
                    delay = 10 * tentativa
                    self.log(f"Rate limit (429) - Aguardando {delay}s (tentativa {tentativa}/{max_tentativas})")
                    time.sleep(delay)
                    return self.enviar_para_ia(texto, tentativa + 1, max_tentativas)
                else:
                    self.log(f"Rate limit (429) - Máximo de tentativas atingido")
                    return None
            
            if response.status_code == 200:
                resultado = response.json()
                conteudo = resultado['choices'][0]['message']['content']
                
                self.log(f"Resposta bruta da IA: {conteudo[:200]}")
                
                conteudo_limpo = conteudo.strip()
                
                if "```" in conteudo_limpo:
                    partes = conteudo_limpo.split("```")
                    for parte in partes:
                        if "{" in parte and "}" in parte:
                            conteudo_limpo = parte.replace("json", "").replace("JSON", "").strip()
                            break
                
                inicio = conteudo_limpo.find('{')
                fim = conteudo_limpo.rfind('}') + 1
                
                if inicio == -1 or fim == 0:
                    self.log(f"ERRO: Não foi possível encontrar JSON válido na resposta")
                    return None
                
                json_str = conteudo_limpo[inicio:fim]
                self.log(f"JSON extraído: {json_str}")
                
                try:
                    dados_json = json.loads(json_str)
                    return dados_json
                except json.JSONDecodeError as e:
                    self.log(f"ERRO ao fazer parse do JSON: {e}")
                    
                    json_str_corrigido = json_str.replace("'", '"')
                    json_str_corrigido = re.sub(r',\s*}', '}', json_str_corrigido)
                    json_str_corrigido = re.sub(r',\s*]', ']', json_str_corrigido)
                    
                    try:
                        dados_json = json.loads(json_str_corrigido)
                        self.log("JSON corrigido com sucesso!")
                        return dados_json
                    except:
                        self.log("Não foi possível corrigir o JSON")
                        return None
            else:
                self.log(f"Erro na API IA: {response.status_code}")
                return None
                
        except Exception as e:
            self.log(f"ERRO ao enviar para IA: {e}")
            self.log(f"Traceback: {traceback.format_exc()}")
            return None
    
    def validar_dados(self, dados_json):
        """Valida apenas VALOR ZERADO"""
        campos_criticos = ['fornecedor', 'data_emissao']
        campos_faltando = []
        
        for campo in campos_criticos:
            valor = dados_json.get(campo)
            if not valor or (isinstance(valor, str) and valor.strip() == ""):
                campos_faltando.append(campo)
        
        valor_nf = dados_json.get('valor_nf', '0,00')
        try:
            valor_limpo = valor_nf.replace('R$', '').replace('.', '').replace(',', '.').strip()
            valor_float = float(valor_limpo)
            if valor_float <= 0:
                campos_faltando.append('valor_nf (zerado)')
        except:
            campos_faltando.append('valor_nf (formato inválido)')
        
        return len(campos_faltando) == 0, campos_faltando
    
    def mover_para_nao_processados(self, pdf_path, motivo=""):
        """Move PDF para pasta de não processados"""
        try:
            data_atual = datetime.now().strftime("%d-%m-%Y")
            pasta_destino = Path(self.pasta_nao_processados) / data_atual
            pasta_destino.mkdir(parents=True, exist_ok=True)
            
            destino_final = pasta_destino / pdf_path.name
            shutil.move(str(pdf_path), str(destino_final))
            self.log(f"PDF movido para NAO PROCESSADOS: {pdf_path.name} - {motivo}")
            return str(destino_final)
        except Exception as e:
            self.log(f"ERRO ao mover para não processados: {e}")
            return None
    
    def mover_para_duplicados(self, pdf_path):
        """Move PDF para pasta de duplicados"""
        try:
            data_atual = datetime.now().strftime("%d-%m-%Y")
            pasta_destino = Path(self.pasta_duplicados) / data_atual
            pasta_destino.mkdir(parents=True, exist_ok=True)
            
            destino_final = pasta_destino / pdf_path.name
            shutil.move(str(pdf_path), str(destino_final))
            self.log(f"PDF DUPLICADO movido para: {destino_final}")
            return str(destino_final)
        except Exception as e:
            self.log(f"ERRO ao mover duplicado: {e}")
            return None
    
    def mover_para_incompletos(self, pdf_path, motivo=""):
        """Move PDF para pasta de incompletos"""
        try:
            data_atual = datetime.now().strftime("%d-%m-%Y")
            pasta_destino = Path(self.pasta_incompletos) / data_atual
            pasta_destino.mkdir(parents=True, exist_ok=True)
            
            destino_final = pasta_destino / pdf_path.name
            shutil.move(str(pdf_path), str(destino_final))
            self.log(f"PDF INCOMPLETO movido para: {destino_final} - {motivo}")
            return str(destino_final)
        except Exception as e:
            self.log(f"ERRO ao mover incompleto: {e}")
            return None
    
    def gravar_no_oracle(self, dados_json, caminho_pdf):
        """Grava a nota fiscal no banco Oracle"""
        try:
            conn = cx_Oracle.connect(user=self.usuario_oracle, password=self.senha_oracle, dsn=self.dsn)
            cursor = conn.cursor()
            
            data_emissao = None
            if dados_json.get('data_emissao'):
                try:
                    data_emissao = datetime.strptime(dados_json['data_emissao'], '%d-%m-%Y')
                except:
                    self.log("AVISO: Erro ao converter data de emissão")
            
            data_vencimento = None
            if dados_json.get('data_vencimento'):
                try:
                    data_vencimento = datetime.strptime(dados_json['data_vencimento'], '%d-%m-%Y')
                except:
                    pass
            
            filial = dados_json.get('filial_rohden')
            if filial == 'NAO_IDENTIFICADA' or not filial:
                filial = "INDEFINIDO"
            
            numero_nf = dados_json.get('numero_nf', '')
            if not numero_nf or numero_nf.strip() == "" or "não especificada" in numero_nf.lower():
                numero_nf = "0"
            
            if numero_nf:
                match = re.search(r'\d+', numero_nf)
                if match:
                    numero_nf = match.group(0)[:50]
                    self.log(f"Numero NF normalizado para: {numero_nf}")
                else:
                    numero_nf = "0"
                    self.log("Numero NF não numérico - definido como 0")
                
                if numero_nf and len(numero_nf) > 50:
                    self.log(f"Aviso: Numero NF truncado para 50 chars.")
                    numero_nf = numero_nf[:50]
            
            self.log("Verificando duplicatas no banco...")
            check_sql = """
                SELECT COUNT(*) 
                FROM SYSROH.TB_NOTASNF_TI 
                WHERE FORNECEDOR = :fornecedor
                  AND NVL(NUMERO_NF, 'NULL') = NVL(:numero_nf, 'NULL')
                  AND DATA_EMISSAO = :data_emissao
                  AND VALOR_NF = :valor_nf
            """
            
            cursor.execute(check_sql, {
                'fornecedor': dados_json.get('fornecedor'),
                'numero_nf': numero_nf,
                'data_emissao': data_emissao,
                'valor_nf': dados_json.get('valor_nf')
            })
            
            count = cursor.fetchone()[0]
            
            if count > 0:
                cursor.close()
                conn.close()
                self.log(f"DUPLICATA REAL detectada no banco")
                return False, "duplicada"
            
            sql = """
                INSERT INTO SYSROH.TB_NOTASNF_TI 
                (FILIAL_ROHDEN, FORNECEDOR, NUMERO_NF, DATA_EMISSAO, DATA_VENCIMENTO, VALOR_NF, CAMINHO_PDF)
                VALUES (:1, :2, :3, :4, :5, :6, :7)
            """
            
            cursor.execute(sql, (
                filial,
                dados_json.get('fornecedor'),
                numero_nf,
                data_emissao,
                data_vencimento,
                dados_json.get('valor_nf'),
                caminho_pdf
            ))
            
            conn.commit()
            cursor.close()
            conn.close()
            
            self.log(f"SUCESSO: Nota gravada no banco com caminho: {caminho_pdf}")
            return True, "sucesso"
            
        except cx_Oracle.IntegrityError as e:
            error_code = e.args[0].code if hasattr(e.args[0], 'code') else None
            if error_code == 12899:
                self.log(f"ERRO ORA-12899 (campo muito longo): {e}")
                return False, "campo_longo"
            else:
                self.log(f"ERRO DE INTEGRIDADE: {e}")
                return False, "duplicada"
        except Exception as e:
            self.log(f"ERRO ao gravar no Oracle: {e}")
            return False, "erro"
    
    def mover_pdf(self, pdf_path, dados_json):
        """Move o PDF para a pasta organizada"""
        try:
            filial = dados_json.get("filial_rohden")
            if filial == "NAO_IDENTIFICADA":
                filial = "INDEFINIDO"
            
            data_emissao = dados_json.get("data_emissao", "")
            
            if data_emissao:
                partes = data_emissao.split("-")
                if len(partes) == 3:
                    dia, mes, ano = partes
                    mes_num = int(mes)
                    mes_nome = self.meses_portugues[mes_num - 1]
                    pasta_destino = Path(self.pasta_destino_base) / ano / f"{mes}-{mes_nome}" / filial / data_emissao
                else:
                    hoje = datetime.now()
                    ano = str(hoje.year)
                    mes = f"{hoje.month:02d}"
                    mes_nome = self.meses_portugues[hoje.month - 1]
                    data_emissao = hoje.strftime("%d-%m-%Y")
                    pasta_destino = Path(self.pasta_destino_base) / ano / f"{mes}-{mes_nome}" / filial / data_emissao
            else:
                hoje = datetime.now()
                ano = str(hoje.year)
                mes = f"{hoje.month:02d}"
                mes_nome = self.meses_portugues[hoje.month - 1]
                data_emissao = hoje.strftime("%d-%m-%Y")
                pasta_destino = Path(self.pasta_destino_base) / ano / f"{mes}-{mes_nome}" / filial / data_emissao
            
            pasta_destino.mkdir(parents=True, exist_ok=True)
            destino_final = pasta_destino / pdf_path.name
            shutil.move(str(pdf_path), str(destino_final))
            
            self.log(f"PDF movido para: {destino_final}")
            return str(destino_final)
            
        except Exception as e:
            self.log(f"ERRO ao mover PDF: {e}")
            return None
    
    def processar_pdf(self, pdf_path):
        """Processa um único PDF"""
        self.log("\n" + "=" * 80)
        self.log(f"PROCESSANDO: {pdf_path.name}")
        self.log("=" * 80)
        
        try:
            texto = self.extrair_texto_primeira_pagina(pdf_path)
            if not texto:
                self.mover_para_nao_processados(pdf_path, "Erro ao extrair texto")
                return False
            
            filial_rohden = self.identificar_filial_rohden(texto)
            
            resultado_ia = self.enviar_para_ia(texto)
            if not resultado_ia:
                self.mover_para_nao_processados(pdf_path, "IA não retornou dados")
                return False
            
            time.sleep(2)
            
            fornecedor_original = resultado_ia.get("fornecedor", "")
            fornecedor_normalizado = self.normalizar_fornecedor(fornecedor_original)
            
            resultado_final = {
                "filial_rohden": filial_rohden,
                "fornecedor": fornecedor_normalizado,
                "numero_nf": resultado_ia.get("numero_nf", ""),
                "data_emissao": resultado_ia.get("data_emissao", ""),
                "data_vencimento": resultado_ia.get("data_vencimento", None),
                "valor_nf": resultado_ia.get("valor_nf", "")
            }
            
            self.log("Dados extraídos:")
            self.log(json.dumps(resultado_final, indent=2, ensure_ascii=False))
            
            valido, campos_faltando = self.validar_dados(resultado_final)
            
            if not valido:
                self.log(f"VALIDAÇÃO FALHOU: {campos_faltando}")
                self.mover_para_nao_processados(pdf_path, f"Campos críticos inválidos: {', '.join(campos_faltando)}")
                return False
            
            falta_filial = filial_rohden == "NAO_IDENTIFICADA"
            numero_nf_raw = resultado_final.get('numero_nf', '')
            falta_numero = not numero_nf_raw or numero_nf_raw.strip() == "" or "não especificada" in numero_nf_raw.lower()
            
            if falta_filial or falta_numero:
                motivo = []
                if falta_filial:
                    motivo.append("sem filial")
                if falta_numero:
                    motivo.append("sem número NF")
                
                caminho_final = self.mover_para_incompletos(pdf_path, " e ".join(motivo))
                if not caminho_final:
                    return False
                
                sucesso_banco, status = self.gravar_no_oracle(resultado_final, caminho_final)
                
                if status == "duplicada":
                    self.mover_para_duplicados(Path(caminho_final))
                    return False
                elif status == "campo_longo":
                    self.log("Numero NF inválido (frase longa) - movendo para incompletos")
                    return False
                
                if sucesso_banco:
                    self.log("SUCESSO: PDF incompleto processado e gravado!")
                    return True
                else:
                    return False
            
            caminho_final = self.mover_pdf(pdf_path, resultado_final)
            if not caminho_final:
                self.log("ERRO ao mover PDF")
                return False
            
            sucesso_banco, status = self.gravar_no_oracle(resultado_final, caminho_final)
            
            if status == "duplicada":
                self.mover_para_duplicados(Path(caminho_final))
                return False
            elif status == "campo_longo":
                self.mover_para_incompletos(Path(caminho_final), "Numero NF inválido (frase longa)")
                return False
            
            if not sucesso_banco:
                return False
            
            self.log("SUCESSO: PDF processado e gravado no banco!")
            return True
            
        except Exception as e:
            self.log(f"ERRO GERAL ao processar {pdf_path.name}: {e}")
            self.log(f"Traceback: {traceback.format_exc()}")
            self.mover_para_nao_processados(pdf_path, f"Erro: {str(e)}")
            return False
    
    def processar_todos(self):
        """Processa todos os PDFs da pasta"""
        self.log("\n" + "=" * 80)
        self.log("INICIANDO PROCESSAMENTO EM LOTE")
        self.log("=" * 80)
        
        inicio = datetime.now()
        
        pdfs = self.pegar_todos_pdfs()
        
        if not pdfs:
            self.log("Nenhum PDF para processar")
            self.log(f"Log salvo em: {self.log_file}")
            return
        
        total = len(pdfs)
        sucesso = 0
        falhas = 0
        
        for i, pdf in enumerate(pdfs, 1):
            self.log(f"\n[{i}/{total}] Processando: {pdf.name}")
            if self.processar_pdf(pdf):
                sucesso += 1
            else:
                falhas += 1
        
        fim = datetime.now()
        tempo_total = fim - inicio
        
        self.log("\n" + "=" * 80)
        self.log("RESUMO DO PROCESSAMENTO")
        self.log("=" * 80)
        self.log(f"Inicio: {inicio.strftime('%H:%M:%S')}")
        self.log(f"Fim: {fim.strftime('%H:%M:%S')}")
        self.log(f"Tempo total: {tempo_total}")
        self.log(f"Total de PDFs: {total}")
        self.log(f"Processados com sucesso: {sucesso}")
        self.log(f"Falharam: {falhas}")
        self.log(f"Log salvo em: {self.log_file}")
        self.log("=" * 80)

if __name__ == "__main__":
    try:
        print("\n" + "=" * 80)
        print("INICIANDO ROBÔ")
        print("=" * 80 + "\n")
        
        processador = ProcessadorPDFIA()
        processador.processar_todos()
        
        print("\n" + "=" * 80)
        print(f"LOG COMPLETO SALVO EM: {processador.log_file}")
        print("=" * 80 + "\n")
        
    except Exception as e:
        print(f"\nERRO CRITICO: {e}")
        traceback.print_exc()