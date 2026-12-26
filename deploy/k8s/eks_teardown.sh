#!/usr/bin/env bash
set -euo pipefail

export AWS_PROFILE=pharma-k8s-eks
export AWS_DEFAULT_REGION=ap-northeast-2
CLUSTER=pharma-eks
NODEGROUP=pharma-eks-nodes
DB=pharma-eks-db
RDS_SG=pharma-eks-rds-sg

log() { echo "$(date -u +%H:%M:%SZ) $*"; }

aws sts get-caller-identity --query Arn --output text >/dev/null || { log "AWS 로그인 확인 실패. aws sso login --profile $AWS_PROFILE"; exit 2; }

if aws rds describe-db-instances --db-instance-identifier "$DB" >/dev/null 2>&1; then
  log "RDS $DB 삭제 시작"
  aws rds delete-db-instance --db-instance-identifier "$DB" \
    --skip-final-snapshot --delete-automated-backups >/dev/null
else
  log "RDS $DB 없음"
fi

if aws eks describe-nodegroup --cluster-name "$CLUSTER" --nodegroup-name "$NODEGROUP" >/dev/null 2>&1; then
  log "노드 그룹 $NODEGROUP 삭제 시작"
  aws eks delete-nodegroup --cluster-name "$CLUSTER" --nodegroup-name "$NODEGROUP" >/dev/null
else
  log "노드 그룹 $NODEGROUP 없음"
fi

log "RDS 삭제 완료 대기"
aws rds wait db-instance-deleted --db-instance-identifier "$DB"
log "RDS 삭제 완료"
SG_ID=$(aws ec2 describe-security-groups --filters Name=group-name,Values="$RDS_SG" \
  --query 'SecurityGroups[0].GroupId' --output text)
if [ "$SG_ID" != "None" ]; then
  for i in $(seq 1 20); do
    if aws ec2 delete-security-group --group-id "$SG_ID" 2>/dev/null; then
      log "보안 그룹 $RDS_SG($SG_ID) 삭제"; break
    fi
    [ "$i" = 20 ] && { log "보안 그룹 삭제 실패(사용 중). 콘솔에서 확인"; exit 1; }
    sleep 15
  done
else
  log "보안 그룹 $RDS_SG 없음"
fi

log "노드 그룹 삭제 완료 대기"
aws eks wait nodegroup-deleted --cluster-name "$CLUSTER" --nodegroup-name "$NODEGROUP" 2>/dev/null || true
log "노드 그룹 삭제 완료"
if aws eks describe-cluster --name "$CLUSTER" >/dev/null 2>&1; then
  log "클러스터 $CLUSTER 삭제 시작"
  aws eks delete-cluster --name "$CLUSTER" >/dev/null
  aws eks wait cluster-deleted --name "$CLUSTER"
  log "클러스터 삭제 완료"
else
  log "클러스터 $CLUSTER 없음"
fi

log "남은 자원 조회"
echo "EKS 클러스터:";       aws eks list-clusters --query clusters --output text
echo "RDS 인스턴스:";       aws rds describe-db-instances --query 'DBInstances[].DBInstanceIdentifier' --output text
echo "RDS 수동 스냅샷:";    aws rds describe-db-snapshots --snapshot-type manual --query 'DBSnapshots[].DBSnapshotIdentifier' --output text
echo "EC2(실행·정지):";     aws ec2 describe-instances --filters Name=instance-state-name,Values=pending,running,stopping,stopped --query 'Reservations[].Instances[].InstanceId' --output text
echo "EBS 볼륨:";           aws ec2 describe-volumes --query 'Volumes[].VolumeId' --output text
echo "탄력적 IP:";          aws ec2 describe-addresses --query 'Addresses[].PublicIp' --output text
echo "보안 그룹(eks·rds):"; aws ec2 describe-security-groups --filters Name=group-name,Values='pharma-eks-*','eks-cluster-sg-*' --query 'SecurityGroups[].GroupName' --output text
echo "EKS 로그 그룹:";      aws logs describe-log-groups --log-group-name-prefix /aws/eks/ --query 'logGroups[].logGroupName' --output text
echo "ECR(남기는 것):";     aws ecr describe-repositories --query 'repositories[].repositoryName' --output text
log "끝"
